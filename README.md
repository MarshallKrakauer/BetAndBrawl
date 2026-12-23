# Bet & Brawl

__Bet & Brawl__ is a 2-4 player betting game. While most betting games focus on races (such as __Camel Up__; __Hot Streak__; and __Ready, Set, Bet__), __Bet & Brawl__ focuses on auto-battles. Players bet on a tournament between four auto-battling robots. In each round, players may bet on the winner and means of victory (i.e. decision or KO) for the bout or exchange cards in a fighter's deck to rig the upcoming bout.

Bouts last up to 6 rounds. Each round consists of a single card draw. Two numbers decide the winner of each round: the value of the card and the meter. Each fighter's meter starts at 0, but the meter can rise or fall based on the pre-bout bets placed by the fighters or by effects written on the cards. The fighter's value for that round equals the number written on the card plus the meter. The higher value wins the round. If both values are the same (or one fighter plays a "cancel" card), the round ends in a tie. If the difference between values is at least four OR a fighter wins three consecutive rounds, the bout ends in a KO. Otherwise, the bout finishes after the 6th round. A fighter wins the bout if that fighter has won more rounds than the opponent. If both fighters win an equal number of rounds, the bout ends in a draw.

Since betting games revolve around odds, I wrote this repository to simulate bouts. The simulations allow me to set fair odds. For example, if draws occur infrequently, I can increase the payoff for correctly betting on a draw. Additionally, the simulations test various rulesets. What if a KO occurs when the difference is 5 rather than 4? What if one fighter starts the bout with a 1 meter advantage? What if we removed draws altogether, and handed the bout to the last fighter who won a round? This repository answers all those questions and more.

## How It Works

### The Deck

The official version of the game uses cards numbered 1 to 5. Each of the four fighters starts with six plain cards: 1, 2, 3, 3, 4, 5. Players rig fights with cards from a shared 36-card deck:

| Card | Plain | Special |
|---|---|---|
| 1 | 4 | 2 charge |
| 2 | 4 | 2 charge |
| 3 | 6 | - |
| 4 | 4 | 2 drain |
| 5 | 4 | 2 drain |
| Cancel | - | 6 |

Changed decks carry over from fight to fight, but each fighter's meter starts every fight at 0. Bet card payouts are in `bet_cards/betting_odds_1_to_5.csv`.

An earlier version used cards numbered 1 to 6, with a punch KO at a gap of five and reset cards. The `one_to_six` folder still simulates that version.

### Core Concepts

- **Rounds** — each round both fighters draw a card. The higher total (card value + meter) wins the round.
- **Meter** — a bonus or penalty added to a fighter's future rounds. Capped at a configurable max.
- **Charge and Drain Cards** — raise or lower the fighter's own meter by 1 after the round.
- **TKO** — winning a set number of consecutive rounds triggers a TKO stoppage.
- **Punch KO** — winning a round by a large enough value gap triggers an immediate KO.
- **Cancel Cards** — force a tie regardless of values, resetting momentum.
- **Reset Cards** — zero out both fighters' meters after the round (1 to 6 version only).

### Configurable Rules

| Parameter | Description |
|---|---|
| Bout Length | Number of rounds (5 or 6) |
| TKO Threshold | Consecutive wins needed for a TKO (3 or 4) |
| Punch KO Threshold | Minimum value gap for a punch KO (4, 5, or 6) |
| Meter Max | Maximum meter value allowed (2 or 3). A maximum of 2 or 3 also implies a minimum of -2 or -3 |
| Fight Allows Draw | Whether equal round wins results in a draw or decision |
| Starting Meter | Red Corner Starting Meter Advantage |

## Playing the Game

Play a simple version against three CPU players. It needs `pygame` and `pandas`:
```
py -3.13 -m user_interface.PlayGame
```

Add `five` to the end to try an experimental version with five bets: Red, Blue, Draw, KO or Decision Victory.

Bets on the tournament result are not included yet.

## Running the Simulator

Install dependencies:
```
py -m pip install streamlit plotly pandas
```

Simulate full six-fight games with random swaps, or with players who swap cards to help their bets:
```
py GameSimulator.py
py RiggedSimulator.py
```

Run the 1 to 6 parameter sweep:
```
py -m one_to_six.main
```

This sweeps all parameter combinations and outputs `one_to_six/all_results.csv`.

## Dashboards

The dashboards show results from the 1 to 6 version. See [DASHBOARDS.md](one_to_six/data_viz/DASHBOARDS.md) for full dashboard documentation.

**Fight Scenario Dashboard** — explore outcomes for a single rule set:
```
py -m streamlit run one_to_six/data_viz/fight_scenario_result_dashboard.py
```

**Rule Comparison Dashboard** — compare how outcomes shift across different values of a rule parameter:
```
py -m streamlit run one_to_six/data_viz/rule_comparison_dashboard.py
```

## Project Structure

| File | Description |
|---|---|
| `GameSimulator.py` | Full six-fight games with random card swaps |
| `RiggedSimulator.py` | Full games where players swap cards to help their bets |
| **`game/`** | **Rules shared by both versions** |
| `game/Bout.py` | Single fight simulation logic |
| `game/Card.py` | Card definitions |
| `game/FighterDeck.py` | Fighter's draw deck |
| `game/GameDeck.py` | Full card pool |
| **`bet_cards/`** | **Printable five-bet cards, and payouts** |
| `bet_cards/archive/` | Printable cards for the regular version |
| `bet_cards/betting_odds_1_to_5.csv` | Bet card payouts and their average value |
| **`fight_cards/`** | **Printable fight card pages** |
| **`player_aid/`** | **One-page rules summary** |
| **`user_interface/`** | **Playable pygame version** |
| `user_interface/PlayGame.py` | The game window |
| `user_interface/GameEngine.py` | Turn rules, betting and CPU players |
| **`one_to_six/`** | **The earlier 1 to 6 version** |
| `one_to_six/main.py` | Parameter sweep entry point |
| `one_to_six/Simulator.py` | Batch fight simulation |
| `one_to_six/database.py` | SQLite result storage |
| `one_to_six/all_results.csv` | Results of the last parameter sweep |
| `one_to_six/data_viz/` | Streamlit dashboards and a heatmap of the sweep results |
