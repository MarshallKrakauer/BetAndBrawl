"""Test whether steeper bet card payouts stop players ganging up on one fighter.

Plays full games between four CPU players with different payout tables, and counts
how often everyone's first bet of a fight backs the same fighter.

Real players may like or dislike company, so each table is tried with two kinds of CPU:
    - 'ignores crowd': only looks at the decks and the payouts.
    - 'likes crowd': a bet looks 0.5 coins better per other player on that side,
      since they will help rig the fight.

Draw cards keep their current payouts throughout. Run from the main project folder:
    py -3.13 PayoutSimulator.py [games per row]
"""
import os
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from RiggedSimulator import BLUE, RED
from user_interface import GameEngine
from user_interface.GameEngine import BET_SIDES, PLAYERS, Game, cpu_turn, load_bet_cards


# For each card from first to last pick: payout if the bet is exactly right, then
# payout if the right fighter wins the other way. None keeps the current cards.
PAYOUT_TABLES = {
    'Current (7/6/4)': None,
    'Current, wrong method pays 0': {'KO': [(7, 0), (6, 0), (4, 0)],
                                     'Decision': [(6, 0), (5, 0), (3, 0)]},
    'Steeper (8/5/2)': {'KO': [(8, 3), (5, 2), (2, 1)],
                        'Decision': [(7, 3), (4, 2), (2, 1)]},
    'Steeper, wrong method pays 0': {'KO': [(8, 0), (5, 0), (2, 0)],
                                     'Decision': [(7, 0), (4, 0), (2, 0)]},
    'Very steep (9/3/1)': {'KO': [(9, 3), (3, 1), (1, 0)],
                           'Decision': [(8, 3), (3, 1), (1, 0)]},
    'Current, wrong method pays 1': {'KO': [(7, 1), (6, 1), (4, 1)],
                                     'Decision': [(6, 1), (5, 1), (3, 1)]},
}
CPU_KINDS = {'ignores crowd': 0, 'likes crowd': -0.5}    # crowd penalty for each kind
GAMES_PER_ROW = 160
GAMES_PER_JOB = 20


def build_bet_cards(table):
    """Return the bet cards with the fighter payouts replaced by those in a table."""
    cards = load_bet_cards()
    if table is None:
        return cards
    for color in ('Red', 'Blue'):
        for method, other in (('KO', 'Decision'), ('Decision', 'KO')):
            for card, (exact, wrong_method) in zip(cards[f'{color} {method}'], table[method]):
                card[f'{color}_{method}'.lower()] = exact
                card[f'{color}_{other}'.lower()] = wrong_method
    return cards


def play_games(table_name, cpu_kind, seed):
    """Play a batch of games and count what happened in the six scheduled fights."""
    random.seed(seed)
    GameEngine.CPU_CROWD_PENALTY = CPU_KINDS[cpu_kind]
    counts = Counter()
    for _ in range(GAMES_PER_JOB):
        game = Game()
        game.bet_cards = build_bet_cards(PAYOUT_TABLES[table_name])
        while not game.is_final:
            if game.phase == 'actions':
                cpu_turn(game)
            elif game.phase == 'fight':
                game.play_round()
            else:
                sides = [BET_SIDES[bets[0][0]] for bets in game.bets if bets]
                biggest = max(sides.count(RED), sides.count(BLUE))
                counts['fights'] += 1
                counts['all_four'] += biggest == 4
                counts['two_sided'] += RED in sides and BLUE in sides
                counts['ko'] += game.result.endswith('ko')
                counts['draw'] += game.result == 'draw'
                game.next_fight()
        counts['coins'] += sum(game.money)
        counts['games'] += 1
    return counts


def main(games_per_row):
    rows = [(table, kind) for kind in CPU_KINDS for table in PAYOUT_TABLES]
    jobs = [(row, seed) for seed in range(games_per_row // GAMES_PER_JOB) for row in rows]
    totals = {row: Counter() for row in rows}
    with ProcessPoolExecutor(max(1, (os.cpu_count() or 2) - 4)) as pool:
        results = pool.map(play_games, *zip(*[(*row, seed) for row, seed in jobs]))
        for (row, _), counts in zip(jobs, results):
            totals[row].update(counts)

    print(f"{'Payouts':<30}{'All 4 same':>11}{'Both backed':>12}{'KO':>7}{'Decision':>10}"
          f"{'Draw':>7}{'Coins each':>12}")
    for (table, kind), total in totals.items():
        if table == next(iter(PAYOUT_TABLES)):
            print(f'-- CPU {kind} --')
        share = {key: total[key] / total['fights'] for key in ('all_four', 'two_sided', 'ko', 'draw')}
        print(f"{table:<30}{share['all_four']:>11.0%}{share['two_sided']:>12.0%}{share['ko']:>7.0%}"
              f"{1 - share['ko'] - share['draw']:>10.0%}{share['draw']:>7.0%}"
              f"{total['coins'] / total['games'] / len(PLAYERS):>12.1f}")


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else GAMES_PER_ROW)
