"""Test a simpler betting game with five stacks: Red, Blue, Draw, KO and Decision Victory.

Red and Blue pay however that fighter wins. KO and Decision Victory pay whoever wins. Those
four pay 0 on a draw and -1 when wrong. Draw cards are the same as in the real game.

Everything else, including the kinds of CPU player, works as in PayoutSimulator.py.
Run from the main project folder:
    py -3.13 FiveBetSimulator.py [games per row]
"""
import os
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from PayoutSimulator import CPU_KINDS, GAMES_PER_JOB, GAMES_PER_ROW
from user_interface import GameEngine
from user_interface.GameEngine import PLAYERS, Game, build_five_bet_cards, cpu_turn


# Payouts for each stack, from first to last pick
PAYOUT_TABLES = {
    'All pay 5/4/3': {'fighter': (5, 4, 3), 'ko': (5, 4, 3), 'decision': (5, 4, 3)},
    'KO pays more': {'fighter': (5, 4, 3), 'ko': (7, 6, 4), 'decision': (4, 3, 2)},
    'Decision pays more': {'fighter': (4, 3, 2), 'ko': (4, 3, 2), 'decision': (6, 5, 4)},
}


def play_games(table_name, cpu_kind, seed):
    """Play a batch of games and count what happened in the six scheduled fights."""
    random.seed(seed)
    GameEngine.CPU_CROWD_PENALTY = CPU_KINDS[cpu_kind]
    counts = Counter()
    for _ in range(GAMES_PER_JOB):
        game = Game(build_five_bet_cards(**PAYOUT_TABLES[table_name]))
        while not game.is_final:
            if game.phase == 'actions':
                cpu_turn(game)
            elif game.phase == 'fight':
                game.play_round()
            else:
                first = [bets[0][0] for bets in game.bets if bets]
                counts['fights'] += 1
                # KO bettors want a mismatch, so they are on the favorite's side
                counts['ganged_up'] += set(first) <= {'Red', 'KO'} or set(first) <= {'Blue', 'KO'}
                counts['ko'] += game.result.endswith('ko')
                counts['draw'] += game.result == 'draw'
                counts['bets'] += len(first)
                counts.update(first)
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

    print(f"{'Payouts':<20}{'Ganged up':>10}{'KO':>6}{'Dec':>6}{'Draw':>6}{'Coins each':>12}"
          f"   First bets: fighter / KO / decision / draw")
    for (table, kind), total in totals.items():
        if table == next(iter(PAYOUT_TABLES)):
            print(f'-- CPU {kind} --')
        fights, bets = total['fights'], total['bets']
        ko, draw = total['ko'] / fights, total['draw'] / fights
        print(f"{table:<20}{total['ganged_up'] / fights:>10.0%}{ko:>6.0%}{1 - ko - draw:>6.0%}{draw:>6.0%}"
              f"{total['coins'] / total['games'] / len(PLAYERS):>12.1f}"
              f"   {(total['Red'] + total['Blue']) / bets:.0%} / {total['KO'] / bets:.0%}"
              f" / {total['Decision Victory'] / bets:.0%} / {total['Draw'] / bets:.0%}")


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else GAMES_PER_ROW)
