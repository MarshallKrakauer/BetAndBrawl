"""Rules and CPU players for a playable four-player game. No drawing happens here.

Where the player aid is silent, this assumes:
    - Everyone can see the fighters' decks and the bets already taken.
    - Bet cards are taken best payout first, and all 15 come back for every fight.
    - A player may take several bet cards per fight, one per turn.
    - The player who goes first rotates each fight.
    - Unplayed fight cards are discarded and two new ones are dealt each fight.
    - Players start with 0 coins and can go negative.
    - Ties in the standings are broken at random.

Bets on the tournament result (the betting cubes) are not included.
"""
import csv
import os
import random
from game.Bout import Bout
from game.FighterDeck import FighterDeck
from GameSimulator import (FIGHTERS, MAX_CARD_VALUE, PUNCH_KO_THRESHOLD, SCHEDULE,
                           SWAPS_PER_FIGHT, FightCardSupply, run_fight)
from RiggedSimulator import BLUE, CARDS_PER_PLAYER, DRAW, RED, best_draw_swap, best_swap


PLAYERS = ('You', 'CPU 1', 'CPU 2', 'CPU 3')
HUMAN = 0
BET_TYPES = ('Red KO', 'Red Decision', 'Draw', 'Blue Decision', 'Blue KO')
BET_SIDES = {'Red KO': RED, 'Red Decision': RED, 'Draw': DRAW,
             'Blue Decision': BLUE, 'Blue KO': BLUE,
             # The five-bet version
             'Red': RED, 'Blue': BLUE, 'KO': 'KO', 'Decision Victory': 'Decision'}
RESULTS = ('red_ko', 'red_decision', 'draw', 'blue_decision', 'blue_ko')

CPU_BEST_SWAP_CHANCE = 0.75    # otherwise the CPU swaps at random
CPU_EXTRA_BET_VALUE = 1.5      # a CPU that already has a bet takes another above this
CPU_CROWD_PENALTY = 1.0        # coins a bet seems worse per other player on that side
CPU_PRACTICE_FIGHTS = 100      # fights a CPU imagines to judge its bets

ODDS_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        '..', 'bet_cards', 'betting_odds_1_to_5.csv')


def load_bet_cards():
    """Read the bet cards.

    Returns:
        dict[str, list[dict]]: For each bet type, its cards from first pick to
            last. Each card maps every result to a payout.
    """
    cards = {bet_type: [] for bet_type in BET_TYPES}
    with open(ODDS_CSV, newline='') as file:
        for row in sorted(csv.DictReader(file), key=lambda row: int(row['pick_order'])):
            cards[row['bet_card']].append({result: int(row[result]) for result in RESULTS})
    return cards


def build_five_bet_cards(fighter=(4, 3, 2), ko=(4, 3, 2), decision=(6, 5, 4)):
    """Build the cards for the five-bet version: Red, Blue, Draw, KO and Decision Victory.

    Red and Blue pay however that fighter wins, and KO and Decision Victory pay whoever wins.
    Those four pay 0 on a draw and -1 when wrong. Draw cards are the usual ones.

    Args:
        fighter, ko, decision (tuple[int, int, int]): Payouts from first to last pick.
    """
    def stack(payouts, wins):
        return [{result: 0 if result == 'draw' else payout if wins(result) else -1
                 for result in RESULTS} for payout in payouts]
    return {
        'Red': stack(fighter, lambda result: result.startswith('red')),
        'Blue': stack(fighter, lambda result: result.startswith('blue')),
        'Draw': load_bet_cards()['Draw'],
        'KO': stack(ko, lambda result: result.endswith('ko')),
        'Decision Victory': stack(decision, lambda result: result.endswith('decision')),
    }


def result_key(winner, is_ko):
    """Turn a fight's winner into a payout column, such as 'red_ko'."""
    if winner == 'draw':
        return 'draw'
    return f"{winner.split('_')[0]}_{'ko' if is_ko else 'decision'}"


class Game:
    """One full game: six scheduled fights, then the last place bout and championship.

    `phase` says what happens next:
        'actions': the current player takes a bet or plays a fight card.
        'fight':   call play_round until the fight ends.
        'result':  the fight is over and paid out; call next_fight.
        'over':    the game has finished.
    """

    def __init__(self, bet_cards=None):
        """Deal a new game.

        Args:
            bet_cards (dict | None): Bet cards as returned by build_five_bet_cards, or
                None for the regular ones.
        """
        self.bet_cards = bet_cards or load_bet_cards()
        self.supply = FightCardSupply()
        self.decks = {name: FighterDeck(MAX_CARD_VALUE) for name in FIGHTERS}
        self.starting_card_ids = {id(card) for deck in self.decks.values() for card in deck.card_list}
        for deck in self.decks.values():
            deck.add_card(self.supply.draw())

        self.money = [0] * len(PLAYERS)
        self.points = dict.fromkeys(FIGHTERS, 0)
        self.log = []
        self.standings = None    # set once the scheduled fights are done
        self.places = {}         # final tournament place of each fighter
        self.fight_number = -1
        self.next_fight()

    # ---- Setting up fights ----

    @property
    def is_final(self):
        """True for the last place bout and the championship."""
        return self.fight_number >= len(SCHEDULE)

    @property
    def title(self):
        if self.fight_number == len(SCHEDULE):
            return 'Last Place Bout'
        if self.is_final:
            return 'Championship Bout'
        return f'Fight {self.fight_number + 1} of {len(SCHEDULE)}'

    @property
    def active_decks(self):
        """The red and blue fighters' decks."""
        return self.decks[self.red], self.decks[self.blue]

    def next_fight(self):
        """Move on to the next fight, or end the game after the championship."""
        self.fight_number += 1
        if self.fight_number == len(SCHEDULE) + 2:
            self.phase = 'over'
            return

        self.cards_added = 0
        self.bets = [[] for _ in PLAYERS]    # (bet type, card) pairs
        self.hands = [[] for _ in PLAYERS]
        self.bets_taken = dict.fromkeys(self.bet_cards, 0)
        self.payouts = [0] * len(PLAYERS)
        self.result = None
        self.rounds = []

        if self.is_final:
            if self.standings is None:
                self.standings = sorted(FIGHTERS, reverse=True,
                                        key=lambda name: (self.points[name], random.random()))
            first = 2 if self.fight_number == len(SCHEDULE) else 0
            self.red, self.blue = self.standings[first:first + 2]
            self.log.append(f'{self.title}: {self.red} vs {self.blue}. No actions this time.')
            self.start_bout()
            return

        self.red, self.blue = SCHEDULE[self.fight_number]
        self.hands = [[self.supply.draw() for _ in range(CARDS_PER_PLAYER)] for _ in PLAYERS]
        self.current = self.fight_number % len(PLAYERS)
        self.phase = 'actions'
        self.log.append(f'{self.title}: {self.red} vs {self.blue}. {PLAYERS[self.current]} first.')

    # ---- Actions ----

    def next_bet(self, bet_type):
        """Return the bet card on top of a pile, or None if the pile is empty."""
        taken = self.bets_taken[bet_type]
        pile = self.bet_cards[bet_type]
        return pile[taken] if taken < len(pile) else None

    def can_act(self):
        """Whether the current player has a fight card to play or a bet card to take."""
        return bool(self.hands[self.current]) or any(self.next_bet(bet) for bet in self.bet_cards)

    def take_bet(self, bet_type):
        """The current player takes the top bet card of a pile."""
        card = self.next_bet(bet_type)
        if self.phase != 'actions' or card is None:
            raise ValueError(f'Cannot take a {bet_type} bet now')
        self.bets[self.current].append((bet_type, card))
        self.bets_taken[bet_type] += 1
        self.log.append(f'{PLAYERS[self.current]}: bet on {bet_type}')
        self.end_turn()

    def play_card(self, hand_index, side, remove_index):
        """The current player adds a fight card to a deck, removes one, and earns a token.

        Args:
            hand_index (int): Which card in the player's hand to play.
            side (int): RED or BLUE, the deck to change.
            remove_index (int): Which card to remove from that deck.
        """
        if self.phase != 'actions':
            raise ValueError('Cannot play a card now')
        cards = self.active_decks[side].card_list
        new_card, removed = self.hands[self.current].pop(hand_index), cards[remove_index]
        cards[remove_index] = new_card
        if id(removed) not in self.starting_card_ids:
            self.supply.discard_pile.append(removed)

        self.money[self.current] += 1
        self.cards_added += 1
        fighter = (self.red, self.blue)[side]
        self.log.append(f'{PLAYERS[self.current]}: {fighter} gains {card_name(new_card)}, '
                        f'loses {card_name(removed)}')
        self.end_turn()

    def end_turn(self):
        """Pass to the next player who can act, or start the fight after six cards."""
        if self.cards_added == SWAPS_PER_FIGHT:
            for hand in self.hands:
                self.supply.discard_pile.extend(hand)
                hand.clear()
            self.start_bout()
            return
        self.current = (self.current + 1) % len(PLAYERS)
        while not self.can_act():
            self.current = (self.current + 1) % len(PLAYERS)

    # ---- Fighting ----

    def start_bout(self):
        self.bout = Bout(*self.active_decks, fight_allows_draw=True,
                         punch_ko_threshold=PUNCH_KO_THRESHOLD)
        self.phase = 'fight'

    def play_round(self):
        """Play one round, and finish the fight if that was the last one."""
        bout = self.bout
        meters = bout.red_corner_meter, bout.blue_corner_meter
        bout.play_round()
        self.rounds.append({
            'cards': [deck.discard[-1] for deck in self.active_decks],
            'meters': meters,
            'winner': bout.round_results[bout.round_number - 1],
        })
        if bout.bout_ended_in_ko or bout.round_number == len(bout.round_results):
            self.finish_bout()

    def finish_bout(self):
        """Decide the winner, return cards to the decks, and pay everyone."""
        self.bout.fight_bout()    # every round is played, so this only settles the winner
        for deck in self.active_decks:
            deck.card_list.extend(deck.discard)
            deck.discard = []

        outcome = self.bout.get_results()
        winner, is_ko = outcome['winner'], bool(outcome['ko_win'])
        names = {'red_corner': self.red, 'blue_corner': self.blue}
        self.result = result_key(winner, is_ko)
        self.phase = 'result'

        if winner == 'draw':
            text = 'Draw'
        else:
            how = 'punch KO' if outcome['punch_ko_win'] else 'TKO' if is_ko else 'decision'
            text = f'{names[winner]} wins by {how}'

        if self.is_final:
            if winner == 'draw':
                text += f', so {self.red} wins from the red corner'
            best_place = 3 if self.fight_number == len(SCHEDULE) else 1
            blue_won = winner == 'blue_corner'
            self.places[self.red] = best_place + blue_won
            self.places[self.blue] = best_place + (not blue_won)
        else:
            self.award_points(winner, is_ko)
            for player, bets in enumerate(self.bets):
                self.payouts[player] = sum(card[self.result] for _, card in bets)
                self.money[player] += self.payouts[player]
        self.result_text = text
        self.log.append(text)

    def award_points(self, winner, is_ko):
        """Give fighters points: KO 4-0, decision 3-1, draw 2-2."""
        if winner == 'draw':
            red_points = blue_points = 2
        else:
            won, lost = (4, 0) if is_ko else (3, 1)
            red_points, blue_points = (won, lost) if winner == 'red_corner' else (lost, won)
        self.points[self.red] += red_points
        self.points[self.blue] += blue_points


def card_name(card):
    """Short name for a card, such as '2 Charge' or 'Cancel'."""
    if card.is_cancel:
        return 'Cancel'
    return f'{card.value}{ {1: " Charge", -1: " Drain"}.get(card.charge, "")}'


# ---- CPU players ----

def estimate_results(game):
    """Guess how likely each result is by imagining fights with the current decks."""
    decks = []
    for deck in game.active_decks:
        copy = FighterDeck(MAX_CARD_VALUE)
        copy.card_list = list(deck.card_list)
        decks.append(copy)
    chances = dict.fromkeys(RESULTS, 0)
    for _ in range(CPU_PRACTICE_FIGHTS):
        winner, outcome = run_fight(*decks, punch_ko_threshold=PUNCH_KO_THRESHOLD)
        chances[result_key(winner, outcome in ('punch_ko', 'tko'))] += 1 / CPU_PRACTICE_FIGHTS
    return chances


def best_bet(game):
    """Find the open bet that looks best to the current player.

    Bets look worse the more other players are on the same side. Otherwise every CPU
    would reach the same answer and back the same fighter. A CPU also never joins another player's draw bet.

    Returns:
        tuple[float, str] | None: Expected payout less the crowd penalty, and bet type, or None if no bet is left.
    """
    others = [bets for player, bets in enumerate(game.bets) if player != game.current]
    crowd = {side: sum(any(BET_SIDES[bet_type] == side for bet_type, _ in bets) for bets in others)
             for side in set(BET_SIDES.values())}
    chances = estimate_results(game)
    options = []
    for bet_type in game.bet_cards:
        card = game.next_bet(bet_type)
        if card is not None and not (bet_type == 'Draw' and crowd[DRAW]):
            expected = sum(chances[result] * card[result] for result in RESULTS)
            options.append((expected - CPU_CROWD_PENALTY * crowd[BET_SIDES[bet_type]], bet_type))
    random.shuffle(options)    # so ties do not always go to the same bet type
    return max(options, key=lambda option: option[0], default=None)


def best_method_swap(game, hand, method):
    """Find the swap that makes a KO or a decision most likely, by imagining fights.

    Returns:
        tuple[int, int, int]: Arguments for Game.play_card.
    """
    options = []
    for i, new_card in enumerate(hand):
        for side, deck in enumerate(game.active_decks):
            tried = set()
            for out, old_card in enumerate(deck.card_list):
                if card_name(old_card) in tried:
                    continue
                tried.add(card_name(old_card))
                deck.card_list[out] = new_card
                chances = estimate_results(game)
                deck.card_list[out] = old_card
                options.append((chances[f'red_{method}'] + chances[f'blue_{method}'], i, side, out))
    return max(options, key=lambda option: option[0])[1:]


def cpu_turn(game):
    """Take the current player's turn: bet first, then mostly rig the fight to match."""
    hand, bets = game.hands[game.current], game.bets[game.current]
    bet = best_bet(game)
    if bet and (not bets or not hand or bet[0] > CPU_EXTRA_BET_VALUE):
        game.take_bet(bet[1])
        return
    if not hand:    # only draw bets are left
        game.take_bet('Draw')
        return

    decks = game.active_decks
    if bets and random.random() < CPU_BEST_SWAP_CHANCE:
        side = BET_SIDES[bets[0][0]]
        if side in ('KO', 'Decision'):
            game.play_card(*best_method_swap(game, hand, side.lower()))
            return
        played, deck, out = (best_draw_swap(hand, decks) if side == DRAW
                             else best_swap(hand, decks, side))
        game.play_card(played, decks.index(deck), out)
    else:
        side = random.choice((RED, BLUE))
        game.play_card(random.randrange(len(hand)), side, random.randrange(len(decks[side].card_list)))
