class Match:
    def __init__(self, first_board, second_board):
        if first_board is second_board:
            raise ValueError("Each player needs a separate board.")
        if not first_board.fleet_ready or not second_board.fleet_ready:
            raise ValueError("Both players must finish placing their fleets.")
        first_board.lock()
        second_board.lock()
        self._boards = (first_board, second_board)
        first_board.lock()
        second_board.lock()
        self._boards = (first_board, second_board)
        self.turn = 0
        self.winner = None
        self._shot_history = ([], [])

    def fire(self, player, cell):
        if self.winner is not None:
            raise ValueError("The match is over.")
        if player != self.turn:
            raise ValueError("It is not your turn.")
        defender = self._boards[1 - player]
        outcome, sunk_length = defender.receive_shot(cell)
        self._shot_history[player].append((cell, outcome, sunk_length))
        if defender.defeated:
            self.winner = player
        elif outcome == "miss":
            self.turn = 1 - player
        return outcome, sunk_length

    def shot_history(self, player):
        if player not in (0, 1):
            raise ValueError("Player must be 0 or 1.")
        return tuple(self._shot_history[player])

    def completed_fleet(self, player):
        """Return a player's ship placements only after the match has finished."""
        if player not in (0, 1):
            raise ValueError("Player must be 0 or 1.")
        if self.winner is None:
            raise ValueError("Completed fleet is unavailable while the match is in progress.")
        return tuple(tuple(ship) for ship in self._boards[player].ships)