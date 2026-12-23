"""A simple pygame window for playing Bet & Brawl against three CPU players.

Run from the main project folder:
    py -3.13 -m user_interface.PlayGame

Add "five" to the end to try the five-bet version: Red, Blue, Draw, KO or Decision Victory.
"""
import os
import sys
import pygame
from GameSimulator import FIGHTERS, SWAPS_PER_FIGHT
from RiggedSimulator import BLUE, RED
from user_interface.GameEngine import HUMAN, PLAYERS, Game, build_five_bet_cards, cpu_turn


WIDTH, HEIGHT = 1000, 720
PANEL_X = 700            # left edge of the scoreboard
CPU_DELAY = 900          # milliseconds before each CPU turn
ROUND_DELAY = 3000       # milliseconds before each round of a fight
CARD_SIZE = (80, 100)

WHITE, BLACK, GRAY = (255, 255, 255), (0, 0, 0), (110, 110, 110)
LIGHT, YELLOW, GOLD = (225, 225, 225), (255, 240, 150), (240, 190, 40)
CORNER_COLORS = ((200, 30, 30), (30, 60, 200))
ROUND_COLORS = {'R': CORNER_COLORS[RED], 'B': CORNER_COLORS[BLUE]}    # draws are black
BET_COLORS = {'Red': CORNER_COLORS[RED], 'Blue': CORNER_COLORS[BLUE], 'Draw': GRAY,
              'KO': BLACK, 'Decision': BLACK}
IMAGE_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bet_cards')
MARK_IMAGES = {'KO': ('explosion.png', (24, 19)), 'Decision Victory': ('gavel.png', (24, 17))}


class App:
    """Draws the game and turns mouse clicks into moves."""

    def __init__(self, five_bets=False):
        self.five_bets = five_bets
        pygame.init()
        pygame.display.set_caption('Bet & Brawl' + (' (five bets)' if five_bets else ''))
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.fonts = {size: pygame.font.SysFont('arial', size) for size in (14, 16, 20, 28, 36)}
        self.mark_images = {}
        for bet_type, (file_name, size) in MARK_IMAGES.items():
            image = pygame.image.load(os.path.join(IMAGE_FOLDER, file_name)).convert_alpha()
            self.mark_images[bet_type] = pygame.transform.smoothscale(image, size)
        self.new_game()

    def new_game(self):
        self.game = Game(build_five_bet_cards() if self.five_bets else None)
        self.selected = None    # index of the chosen card in your hand
        self.wait = CPU_DELAY
        self.round_wait = ROUND_DELAY
        self.buttons = []       # (rectangle, function) pairs, rebuilt on every draw

    @property
    def my_turn(self):
        return self.game.phase == 'actions' and self.game.current == HUMAN

    # ---- Input ----

    def update(self, milliseconds):
        """Let a CPU player act, or play the next round, once its delay has passed."""
        if self.game.phase == 'fight':
            self.round_wait -= milliseconds
            if self.round_wait <= 0:
                self.play_round()
            return
        if self.game.phase == 'actions' and not self.my_turn:
            self.wait -= milliseconds
            if self.wait <= 0:
                cpu_turn(self.game)
                self.wait = CPU_DELAY

    def play_round(self):
        self.game.play_round()
        self.round_wait = ROUND_DELAY

    def click(self, position):
        for rect, action in self.buttons:
            if rect.collidepoint(position):
                action()
                return

    def select(self, index):
        self.selected = None if self.selected == index else index

    def play_selected(self, side, remove_index):
        self.game.play_card(self.selected, side, remove_index)
        self.selected = None

    def take_bet(self, bet_type):
        self.game.take_bet(bet_type)
        self.selected = None

    # ---- Drawing ----

    def text(self, words, x, y, size=16, color=BLACK, center=False):
        image = self.fonts[size].render(str(words), True, color)
        self.screen.blit(image, image.get_rect(center=(x, y)) if center else (x, y))

    def button(self, rect, action, fill=LIGHT):
        """Draw a box, and make it clickable if it has an action."""
        rect = pygame.Rect(rect)
        pygame.draw.rect(self.screen, fill, rect)
        pygame.draw.rect(self.screen, BLACK, rect, 2 if action else 1)
        if action:
            self.buttons.append((rect, action))
        return rect

    def card(self, card, x, y, action=None, fill=WHITE):
        rect = self.button((x, y, *CARD_SIZE), action, fill)
        self.text('X' if card.is_cancel else card.value, rect.centerx, y + 38, 36, center=True)
        label = 'Cancel' if card.is_cancel else {1: 'Charge', -1: 'Drain'}.get(card.charge, '')
        self.text(label, rect.centerx, y + 80, 16, center=True)

    def draw(self):
        self.buttons = []
        self.screen.fill(WHITE)
        if self.game.phase == 'over':
            self.draw_game_over()
        else:
            self.draw_heading()
            if self.game.phase == 'actions':
                self.draw_actions()
            else:
                self.draw_fight()
            self.draw_panel()
        pygame.display.flip()

    def draw_heading(self):
        game = self.game
        self.text(game.title, 20, 14, 28)
        self.text(f'{game.red} (red)  vs  {game.blue} (blue)', 255, 20, 20)
        self.draw_tracker()

    def draw_actions(self):
        game = self.game
        choosing = self.my_turn and self.selected is not None
        for side, (name, deck) in enumerate(zip((game.red, game.blue), game.active_decks)):
            top = 65 + side * 140
            self.text(f"Fighter {name}'s deck", 20, top, 20, CORNER_COLORS[side])
            order = sorted(range(len(deck.card_list)),
                           key=lambda i: (deck.card_list[i].value, deck.card_list[i].charge))
            for column, i in enumerate(order):
                action = (lambda s=side, r=i: self.play_selected(s, r)) if choosing else None
                self.card(deck.card_list[i], 20 + column * 92, top + 28, action,
                          YELLOW if choosing else WHITE)

        self.text('Your fight cards', 20, 350, 20)
        for i, card in enumerate(game.hands[HUMAN]):
            action = (lambda index=i: self.select(index)) if self.my_turn else None
            self.card(card, 20 + i * 92, 378, action, YELLOW if i == self.selected else WHITE)
        self.text('Playing a card earns 1 coin.', 230, 420)

        self.text('Bet cards', 20, 495, 20)
        for column, bet_type in enumerate(self.game.bet_cards):
            self.draw_bet(bet_type, 20 + column * 132)

        if not self.my_turn:
            message = f'{PLAYERS[game.current]} is thinking...'
        elif choosing:
            message = 'Click a card in either deck to replace it, or your card again to put it back.'
        else:
            message = 'Your turn: click one of your fight cards, or take a bet card.'
        self.text(message, 20, 684, 20)

    def draw_tracker(self):
        """Draw the six squares: coins left while betting, round winners during the fight."""
        game = self.game
        betting = game.phase == 'actions'
        coins = SWAPS_PER_FIGHT - game.cards_added
        for i in range(SWAPS_PER_FIGHT):
            fill = WHITE
            if not betting and i < len(game.rounds):
                fill = ROUND_COLORS.get(game.rounds[i]['winner'], BLACK)
            rect = self.button((436 + i * 42, 8, 36, 36), None, fill)
            if betting and i < coins:
                pygame.draw.circle(self.screen, GOLD, rect.center, 13)
                pygame.draw.circle(self.screen, BLACK, rect.center, 13, 1)
        if betting:
            words = 'Last coin: next fight card starts the fight!' if coins == 1 else f'{coins} coins left before the fight'
        else:
            words = 'Round winners (black = draw)'
        self.text(words, 436, 47, 14, GRAY)

    def draw_marks(self, bet_type, x):
        """Mark a bet card's place in its pile as on the printed cards: 3 on the first, 1 on the last.

        Draw cards have squares, decision cards hollow dots, and the rest filled dots. In the
        five-bet version, KO cards have explosions, draw cards split circles, and decision
        cards gavels.
        """
        color = BET_COLORS[bet_type.split()[0]]
        count = len(self.game.bet_cards[bet_type]) - self.game.bets_taken[bet_type]
        for i in range(count):
            center = (x + 62 + round((i - (count - 1) / 2) * 28), 562)
            if bet_type in self.mark_images:
                image = self.mark_images[bet_type]
                self.screen.blit(image, image.get_rect(center=center))
            elif bet_type == 'Draw' and self.five_bets:
                pygame.draw.circle(self.screen, BLACK, center, 8, 1)
                pygame.draw.line(self.screen, BLACK, (center[0], center[1] - 7), (center[0], center[1] + 7))
            elif bet_type == 'Draw':
                rect = pygame.Rect(0, 0, 13, 13)
                rect.center = center
                pygame.draw.rect(self.screen, BLACK, rect, 1)
            else:
                pygame.draw.circle(self.screen, color, center, 7, 2 if 'Decision' in bet_type else 0)

    def draw_bet(self, bet_type, x):
        """Draw the top bet card of a pile with its payouts."""
        card = self.game.next_bet(bet_type)
        action = (lambda: self.take_bet(bet_type)) if card and self.my_turn else None
        self.button((x, 523, 124, 148), action, WHITE if card else LIGHT)
        self.text(bet_type, x + 62, 540, 16, BET_COLORS[bet_type.split()[0]], center=True)
        if card is None:
            self.text('None left', x + 62, 600, 16, GRAY, center=True)
            return
        self.draw_marks(bet_type, x)
        if bet_type in ('Red', 'Blue'):
            rows = {'Red wins': card['red_ko'], 'Blue wins': card['blue_ko'], 'Draw': card['draw']}
        elif self.five_bets:
            rows = {'KO': card['red_ko'], 'Dec. victory': card['red_decision'], 'Draw': card['draw']}
        else:
            rows = {result.replace('_', ' ').title().replace('Ko', 'KO'): card[result] for result in card}
        for row, (result, payout) in enumerate(rows.items()):
            self.text(result, x + 8, 574 + row * 19, 14)
            self.text(f'{payout:+d}' if payout else '0', x + 96, 574 + row * 19, 14)

    def draw_fight(self):
        game = self.game
        for side, name in enumerate((game.red, game.blue)):
            self.text(f'Fighter {name}', 20, 95 + side * 175, 20, CORNER_COLORS[side])
            meter = (game.bout.red_corner_meter, game.bout.blue_corner_meter)[side]
            self.text(f'Meter now: {meter:+d}' if meter else 'Meter now: 0', 150, 98 + side * 175)
        for column, played in enumerate(game.rounds):
            x = 20 + column * 108
            self.text(f'Round {column + 1}', x + 40, 75, 16, center=True)
            for side, card in enumerate(played['cards']):
                y = 125 + side * 175
                won = played['winner'] == 'RB'[side]
                self.card(card, x, y, fill=YELLOW if won else WHITE)
                meter = played['meters'][side]
                total = 'Cancel' if card.is_cancel else (
                    f'{card.value} {meter:+d} = {card.value + meter}' if meter else str(card.value))
                self.text(total, x + 40, y + 112, 16, center=True)
        self.text('Yellow cards won the round.', 20, 430, 16, GRAY)

        if game.phase == 'fight':
            seconds = max(1, -(-self.round_wait // 1000))    # rounded up
            self.text(f'Round {len(game.rounds) + 1} in {seconds}...', 20, 460, 28)
            rect = self.button((20, 600, 220, 56), self.play_round)
            self.text('Skip the wait', *rect.center, 20, center=True)
            return

        self.text(game.result_text, 20, 460, 28)
        if not game.is_final:
            for player, payout in enumerate(game.payouts):
                bets = ', '.join(bet_type for bet_type, _ in game.bets[player]) or 'no bets'
                self.text(f'{PLAYERS[player]}: {payout:+d}  ({bets})', 20, 500 + player * 22)
        rect = self.button((20, 600, 220, 56), game.next_fight)
        self.text('Final results' if game.title.startswith('Champ') else 'Next fight',
                  *rect.center, 20, center=True)

    def draw_panel(self):
        """Draw the scoreboard, the fighters' points and the latest moves."""
        game = self.game
        pygame.draw.line(self.screen, BLACK, (PANEL_X - 10, 0), (PANEL_X - 10, HEIGHT))
        self.text('Players', PANEL_X, 14, 20)
        for player, name in enumerate(PLAYERS):
            y = 44 + player * 64
            marker = '> ' if game.phase == 'actions' and player == game.current else ''
            self.text(f'{marker}{name}: {game.money[player]} coins', PANEL_X, y, 16)
            bets = [bet_type.replace('Decision', 'Dec') for bet_type, _ in game.bets[player]]
            for line in range(2):
                words = ', '.join(bets[line * 4:line * 4 + 4])
                self.text(words or ('' if line else 'No bets'), PANEL_X + 10, y + 20 + line * 17, 14, GRAY)

        self.text('Fighter points', PANEL_X, 310, 20)
        for i, name in enumerate(sorted(FIGHTERS, key=game.points.get, reverse=True)):
            self.text(f'{name}: {game.points[name]}', PANEL_X + i * 70, 338)

        self.text('Latest moves', PANEL_X, 375, 20)
        for i, line in enumerate(game.log[-16:]):
            self.text(line, PANEL_X, 403 + i * 19, 14)

    def draw_game_over(self):
        game = self.game
        best = max(game.money)
        winners = [PLAYERS[i] for i, money in enumerate(game.money) if money == best]
        verb = 'win' if winners == ['You'] or len(winners) > 1 else 'wins'
        self.text(f"{' and '.join(winners)} {verb} with {best} coins!", WIDTH // 2, 100, 36, center=True)
        for row, i in enumerate(sorted(range(len(PLAYERS)), key=lambda i: -game.money[i])):
            self.text(f'{PLAYERS[i]}: {game.money[i]} coins', 200, 200 + row * 40, 28)
        for row, name in enumerate(sorted(game.places, key=game.places.get)):
            self.text(f'{game.places[name]}. Fighter {name}', 600, 200 + row * 40, 28)
        rect = self.button((390, 450, 220, 56), self.new_game)
        self.text('Play again', *rect.center, 20, center=True)

    def run(self):
        clock = pygame.time.Clock()
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    return
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    self.click(event.pos)
            self.update(clock.tick(30))
            self.draw()


if __name__ == '__main__':
    App(five_bets='five' in sys.argv[1:]).run()
