# Part of the FIFA World Cup 2026 prediction module.
from odoo import api, fields, models


class WorldcupPlayer(models.Model):
    _name = 'worldcup.player'
    _description = 'World Cup Player'
    # Scoreboard order: most points first, then nickname for stable ties.
    _order = 'total_points desc, nickname asc'

    user_id = fields.Many2one('res.users', string='User', required=True, ondelete='cascade')
    nickname = fields.Char(string='Nickname', required=True)
    prediction_ids = fields.One2many('worldcup.prediction', 'player_id', string='Predictions')

    total_points = fields.Integer(string='Points', compute='_compute_stats', store=True)
    prediction_count = fields.Integer(string='# Predictions', compute='_compute_stats', store=True)
    # Rank depends on *other* players' scores, so it is recomputed on read.
    rank = fields.Integer(string='Rank', compute='_compute_rank')

    # Per-player breakdown (powers the "My Stats" page).
    exact_count = fields.Integer(string='Exact Scores', compute='_compute_breakdown', store=True)
    diff_count = fields.Integer(string='Winner + Difference', compute='_compute_breakdown', store=True)
    winner_count = fields.Integer(string='Winner Only', compute='_compute_breakdown', store=True)
    wrong_count = fields.Integer(string='Wrong Guesses', compute='_compute_breakdown', store=True)
    pending_count = fields.Integer(string='Pending', compute='_compute_breakdown', store=True)

    _unique_user = models.Constraint(
        'unique(user_id)',
        "This user already has a World Cup player profile.",
    )
    _unique_nickname = models.Constraint(
        'unique(nickname)',
        "That nickname is already taken — please pick another one.",
    )

    @api.depends('prediction_ids.points')
    def _compute_stats(self):
        for player in self:
            player.total_points = sum(player.prediction_ids.mapped('points'))
            player.prediction_count = len(player.prediction_ids)

    def _compute_rank(self):
        # Rank everyone once, then look up each record in this recordset.
        ordered = self.search([], order='total_points desc, nickname asc')
        rank_by_id = {player.id: position + 1 for position, player in enumerate(ordered)}
        for player in self:
            player.rank = rank_by_id.get(player.id, 0)

    @api.depends('prediction_ids.points', 'prediction_ids.match_id.state')
    def _compute_breakdown(self):
        for player in self:
            exact = diff = winner = wrong = pending = 0
            for pred in player.prediction_ids:
                if pred.match_id.state == 'finished':
                    points = pred.points
                    if points == 3:
                        exact += 1
                    elif points == 2:
                        diff += 1
                    elif points == 1:
                        winner += 1
                    else:
                        wrong += 1
                else:
                    pending += 1
            player.exact_count = exact
            player.diff_count = diff
            player.winner_count = winner
            player.wrong_count = wrong
            player.pending_count = pending
