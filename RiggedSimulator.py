"""Simulate the 1-5 game with players who swap cards to help their bets.

In each fight every player backs one fighter, except that one player may bet on a
draw instead. There is never more than one draw bettor, since draw cards pay less
for each later pick. On their turn they usually make the
best swap available from their two cards: either put a good card in their own
fighter's deck in place of its worst, or put a bad card in the opponent's deck in
place of its best. Low and high cards therefore leave most often and middle cards
tend to stay (a U-shaped distribution). The draw bettor makes the swap that most
raises the chance of a draw: evening out the fighters, adding cancel cards and removing
extreme cards.

Not modeled: bets on how a fighter wins, and Bet Card or token turns.
Players tend to pile onto the same fighter, though that may be suboptimal; use
`split` to compare an even split with piling on.
"""
import random
import pandas as pd
from GameSimulator import SWAPS_PER_FIGHT, outcome_rates, simulate_games


PLAYERS = 4
CARDS_PER_PLAYER = 2
RED, BLUE, DRAW = 0, 1, 2   # what a player can bet on

# What each card is worth to the fighter holding it, on the scale of plain cards.
# Measured by how often a fighter wins with the card in an otherwise typical deck.
CANCEL_WORTH = 3.0
CARD_WORTH = {   # (value, charge): worth
    (1, 0): 0.9, (2, 0): 2.1, (3, 0): 3.0, (4, 0): 3.9, (5, 0): 5.0,
    (1, 1): 2.6, (2, 1): 4.1, (4, -1): 1.9, (5, -1): 3.3,
}

# How each trait of the two active decks shifts the chance of a draw. Fitted with a
# logistic regression on 240,000 simulated fights.
DRAW_WEIGHT_WORTH_GAP = -0.24   # per point of difference in total card worth
DRAW_WEIGHT_CANCEL = 0.15       # per cancel card
DRAW_WEIGHT_EXTREME = -0.08     # per point a card's value is away from 3


def card_worth(card):
    """Return how much a card helps the fighter holding it."""
    return CANCEL_WORTH if card.is_cancel else CARD_WORTH[card.value, card.charge]


def choose_sides(split=None, draw_bettor=False):
    """Pick what each player bets on (RED, BLUE or DRAW).

    Args:
        split (int | None): How many players back the more popular fighter, or
            None for each player to pick at random.
        draw_bettor (bool): If True, one player bets on a draw and only the other
            three back a fighter. Defaults to False.
    """
    backers = PLAYERS - draw_bettor
    if split is None:
        sides = [random.randrange(2) for _ in range(backers)]
    else:
        popular = random.randrange(2)
        sides = [popular] * split + [1 - popular] * (backers - split)
    if draw_bettor:
        sides.append(DRAW)
    if draw_bettor or split is not None:
        random.shuffle(sides)
    return sides


def best_swap(hand, decks, side):
    """Find the swap that most helps the backed fighter.

    Returns:
        tuple[int, FighterDeck, int]: Index of the hand card to play, the deck to
            play it into, and the index of the card to remove from that deck.
    """
    own, other = decks[side], decks[1 - side]
    own_worth = [card_worth(card) for card in own.card_list]
    other_worth = [card_worth(card) for card in other.card_list]
    worst, best = min(own_worth), max(other_worth)

    options = []
    for i, card in enumerate(hand):
        options.append((card_worth(card) - worst, i, own, own_worth.index(worst)))
        options.append((best - card_worth(card), i, other, other_worth.index(best)))
    return max(options, key=lambda option: option[0])[1:]


def best_draw_swap(hand, decks):
    """Find the swap that most raises the chance of a draw.

    Returns:
        tuple[int, FighterDeck, int]: As in best_swap.
    """
    def evenness(card):
        """Score the traits of one card that do not depend on the rest of the decks."""
        return DRAW_WEIGHT_CANCEL if card.is_cancel else DRAW_WEIGHT_EXTREME * abs(card.value - 3)

    red_worth, blue_worth = (sum(card_worth(card) for card in deck.card_list) for deck in decks)
    options = []
    for deck, sign in zip(decks, (1, -1)):
        for i, new_card in enumerate(hand):
            for out, old_card in enumerate(deck.card_list):
                gap = red_worth - blue_worth + sign * (card_worth(new_card) - card_worth(old_card))
                score = DRAW_WEIGHT_WORTH_GAP * abs(gap) + evenness(new_card) - evenness(old_card)
                options.append((score, i, deck, out))
    return max(options, key=lambda option: option[0])[1:]


def rigged_swap(rigging=0.75, split=None, draw_bettor_chance=1):
    """Build a swap function for simulate_games.

    Args:
        rigging (float): Chance that a player makes their best swap rather than a
            random one, from 0 to 1. Defaults to 0.75, which is a guess.
        split (int | None): See choose_sides.
        draw_bettor_chance (float): Chance that a fight has a draw bettor. Defaults to 1.

    Returns:
        callable: The swap function. Its `sides` attribute lists every fight's
            sides, in the order the fights were played.
    """
    def swap(decks, starting_card_ids, supply):
        hands = [[supply.draw() for _ in range(CARDS_PER_PLAYER)] for _ in range(PLAYERS)]
        draw_bettor = draw_bettor_chance > 0 and random.random() < draw_bettor_chance
        sides = choose_sides(split, draw_bettor)
        swap.sides.append(sides)

        # Players take turns, so the first two play both cards and the others play one
        for turn in range(SWAPS_PER_FIGHT):
            hand, side = hands[turn % PLAYERS], sides[turn % PLAYERS]
            if random.random() < rigging:
                played, deck, out = (best_draw_swap(hand, decks) if side == DRAW
                                     else best_swap(hand, decks, side))
            else:
                played, deck = random.randrange(len(hand)), random.choice(decks)
                out = random.randrange(len(deck.card_list))
            removed = deck.card_list.pop(out)
            deck.card_list.append(hand.pop(played))
            if id(removed) not in starting_card_ids:
                supply.discard_pile.append(removed)

        for hand in hands:
            supply.discard_pile.extend(hand)

    swap.sides = []
    return swap


def simulate_rigged_games(num_games=10_000, rigging=0.75, split=None, draw_bettor_chance=1,
                          **game_options):
    """Play many 1-5 games with rigged swaps.

    Args:
        num_games (int): Number of games to play. Defaults to 10,000.
        rigging (float): See rigged_swap.
        split (int | None): See choose_sides.
        draw_bettor_chance (float): See rigged_swap.
        **game_options: Passed to simulate_games.

    Returns:
        pd.DataFrame: The simulate_games table plus red_backers and blue_backers,
            the number of players backing each corner, and draw_bettor (True or False).
    """
    swap = rigged_swap(rigging, split, draw_bettor_chance)
    fights = simulate_games(num_games, swap=swap, **game_options)
    fights['red_backers'] = [sides.count(RED) for sides in swap.sides]
    fights['blue_backers'] = [sides.count(BLUE) for sides in swap.sides]
    fights['draw_bettor'] = [DRAW in sides for sides in swap.sides]
    return fights


if __name__ == '__main__':
    scenarios = {
        'Random swaps': (0, 0),
        '75% rigged, no draw bettor': (0.75, 0),
        '75% rigged, draw bettor in half of fights': (0.75, 0.5),
        '75% rigged, draw bettor in every fight': (0.75, 1),
        '100% rigged, draw bettor in every fight': (1, 1),
    }
    table = pd.DataFrame({
        name: outcome_rates(simulate_rigged_games(5_000, rigging, draw_bettor_chance=chance)).loc['All']
        for name, (rigging, chance) in scenarios.items()
    }).T
    print('How fights end (% of fights)')
    print(table.to_string())
