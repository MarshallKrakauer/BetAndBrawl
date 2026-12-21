"""Simulate full four-fighter games: a six-fight round robin with decks that carry over.

Plays the 1-5 version by default: 1s and 2s can charge, 4s and 5s can drain, 3s are
always plain, and a punch KO needs a gap of 4. For the 1-6 game, pass max_value=6
and punch_ko_threshold=5.

The finals, points, betting and 1-point tokens are not modeled. Where the player
aid is silent, or where players would make a choice, this simulation assumes:
    - All six swaps happen every fight, split at random between the two fighters.
    - The card added and the card removed are picked at random.
    - Each fighter starts the game with six cards (1, 2, 3, 3, 4, 5, or 1-6 in the
      1-6 game) plus one random fight card.
    - Removed and unplayed fight cards are discarded, and the discard pile is
      reshuffled when the draw pile runs out. Removed starting cards leave the game.
"""
import random
import pandas as pd
from Bout import Bout
from FighterDeck import FighterDeck
from GameDeck import GameDeck


FIGHTERS = ('A', 'B', 'C', 'D')
SCHEDULE = [('A', 'B'), ('C', 'D'), ('A', 'C'), ('B', 'D'), ('A', 'D'), ('B', 'C')]
MAX_CARD_VALUE = 5
PUNCH_KO_THRESHOLD = 4
SWAPS_PER_FIGHT = 6
CARDS_DEALT_PER_FIGHT = 8   # 2 to each of 4 players; 6 get played
OUTCOMES = ['punch_ko', 'tko', 'decision', 'draw']


class FightCardSupply:
    """The shared fight cards: a draw pile, and a discard pile that refills it."""

    def __init__(self, all_ones_charge=False, num_cancel_cards=6, max_value=MAX_CARD_VALUE):
        """Start with a full, shuffled game deck and no discards."""
        self.draw_pile = GameDeck(all_ones_charge, num_cancel_cards, max_value).card_list
        self.discard_pile = []

    def draw(self):
        """Draw one card, reshuffling the discards into the draw pile if it is empty."""
        if not self.draw_pile:
            self.draw_pile, self.discard_pile = self.discard_pile, []
            random.shuffle(self.draw_pile)
        return self.draw_pile.pop()


def swap_cards(decks, starting_card_ids, supply):
    """Deal fight cards and randomly swap six of them into the two active decks.

    Args:
        decks (tuple[FighterDeck, FighterDeck]): The active fighters' decks.
        starting_card_ids (set[int]): ids of the starting cards, which are
            not fight cards and so never enter the discard pile.
        supply (FightCardSupply): The shared fight cards.
    """
    dealt = [supply.draw() for _ in range(CARDS_DEALT_PER_FIGHT)]
    random.shuffle(dealt)

    for new_card in dealt[:SWAPS_PER_FIGHT]:
        cards = random.choice(decks).card_list
        # NOTE: real swaps are not random. Players bet on a fighter to win or lose, so
        # they remove the lowest cards (to help) or the highest (to hurt) most often, and
        # middle cards tend to stay: a U-shaped distribution. The card added likely follows the same goal.
        # Players also tend to pile onto the same fighter, though that may be suboptimal.
        # Measured card values for ranking swaps in the 1-5 game, on the scale of plain
        # cards: 1 charge = 2.6, 2 charge = 4.1, 4 drain = 1.9, 5 drain = 3.3, dodge = 3.0.
        removed = cards.pop(random.randrange(len(cards)))
        cards.append(new_card)
        if id(removed) not in starting_card_ids:
            supply.discard_pile.append(removed)

    supply.discard_pile.extend(dealt[SWAPS_PER_FIGHT:])


def run_fight(red_deck, blue_deck, **bout_rules):
    """Fight one bout, then return played cards to each fighter's deck.

    Returns:
        str: How the fight ended (one of OUTCOMES).
    """
    bout = Bout(red_deck, blue_deck, fight_allows_draw=True, **bout_rules)
    bout.fight_bout()
    for deck in (red_deck, blue_deck):
        deck.card_list.extend(deck.discard)
        deck.discard = []

    result = bout.get_results()
    if result['punch_ko_win']:
        return 'punch_ko'
    if result['tko_win']:
        return 'tko'
    return 'draw' if result['winner'] == 'draw' else 'decision'


def simulate_game(all_ones_charge=False, num_cancel_cards=6, max_value=MAX_CARD_VALUE,
                  punch_ko_threshold=PUNCH_KO_THRESHOLD, **bout_rules):
    """Play one six-fight game.

    Returns:
        list[str]: How each fight ended, in schedule order.
    """
    supply = FightCardSupply(all_ones_charge, num_cancel_cards, max_value)
    decks = {name: FighterDeck(max_value) for name in FIGHTERS}
    starting_card_ids = {id(card) for deck in decks.values() for card in deck.card_list}
    for deck in decks.values():
        deck.add_card(supply.draw())

    outcomes = []
    for red, blue in SCHEDULE:
        swap_cards((decks[red], decks[blue]), starting_card_ids, supply)
        outcomes.append(run_fight(decks[red], decks[blue],
                                  punch_ko_threshold=punch_ko_threshold, **bout_rules))
    return outcomes


def simulate_games(num_games=10_000, random_seed=15, all_ones_charge=False,
                   num_cancel_cards=6, max_value=MAX_CARD_VALUE,
                   punch_ko_threshold=PUNCH_KO_THRESHOLD, **bout_rules):
    """Play many full games.

    Args:
        num_games (int): Number of games to play. Defaults to 10,000.
        random_seed (int): RNG seed for reproducible results. Defaults to 15.
        all_ones_charge (bool): Passed to GameDeck. Defaults to False.
        num_cancel_cards (int): Passed to GameDeck. Defaults to 6.
        max_value (int): Highest card value, 5 or 6. Defaults to 5.
        punch_ko_threshold (int): Gap needed for a punch KO. Defaults to 4.
        **bout_rules: Other rule overrides passed to Bout, such as tko_threshold.

    Returns:
        pd.DataFrame: One row per fight with columns game, fight (1-6) and outcome.
    """
    random.seed(random_seed)
    rows = [
        (game, fight, outcome)
        for game in range(num_games)
        for fight, outcome in enumerate(
            simulate_game(all_ones_charge, num_cancel_cards, max_value, punch_ko_threshold, **bout_rules), start=1)
    ]
    return pd.DataFrame(rows, columns=['game', 'fight', 'outcome'])


def _add_totals(table):
    """Add combined columns: any KO, and went the distance (decision or draw)."""
    table = table.reindex(columns=OUTCOMES, fill_value=0)
    table['any_ko'] = table['punch_ko'] + table['tko']
    table['went_distance'] = table['decision'] + table['draw']
    return table


def outcome_rates(fights):
    """Percentage of fights ending each way, for each fight slot and overall."""
    rates = pd.crosstab(fights['fight'], fights['outcome'], normalize='index', margins=True)
    return (_add_totals(rates) * 100).round(1)


def per_game_counts(fights):
    """Percentage of games containing exactly N fights with each outcome."""
    counts = _add_totals(pd.crosstab(fights['game'], fights['outcome']))
    spread = counts.apply(lambda col: col.value_counts(normalize=True))
    spread = spread.reindex(range(len(SCHEDULE) + 1)).fillna(0)
    return (spread * 100).round(1).rename_axis('fights_in_game')


if __name__ == '__main__':
    results = simulate_games()
    print('How fights end (% of fights)')
    print(outcome_rates(results).to_string())
    print('\nHow many per game (% of games)')
    print(per_game_counts(results).to_string())
