# Part of the FIFA World Cup 2026 prediction module.
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Keep in sync with worldcup.match.LOCK_HOURS.
LOCK_HOURS = 12


class WorldcupPrediction(models.Model):
    _name = 'worldcup.prediction'
    _description = 'World Cup Prediction'
    _order = 'kickoff desc'

    player_id = fields.Many2one('worldcup.player', string='Player', required=True, ondelete='cascade')
    user_id = fields.Many2one(related='player_id.user_id', string='User', store=True, readonly=True)
    match_id = fields.Many2one('worldcup.match', string='Match', required=True, ondelete='cascade')

    kickoff = fields.Datetime(related='match_id.kickoff', string='Kick-off', store=True)

    home_score_pred = fields.Integer(string='Predicted Home', required=True)
    away_score_pred = fields.Integer(string='Predicted Away', required=True)

    points = fields.Integer(string='Points', compute='_compute_points', store=True)
    # Non-stored: depends on the current time.
    is_locked = fields.Boolean(string='Locked', compute='_compute_is_locked')

    _unique_player_match = models.Constraint(
        'unique(player_id, match_id)',
        "You have already made a prediction for this match.",
    )

    @staticmethod
    def _score(pred_home, pred_away, real_home, real_away):
        """Points for one predicted score vs the real result.

        3 = exact score, 2 = right winner *and* goal difference,
        1 = right winner only, 0 = wrong winner.
        """
        if pred_home == real_home and pred_away == real_away:
            return 3
        pred_diff = pred_home - pred_away
        real_diff = real_home - real_away
        same_outcome = (
            (pred_diff > 0 and real_diff > 0)        # both home wins
            or (pred_diff < 0 and real_diff < 0)     # both away wins
            or (pred_diff == 0 and real_diff == 0)   # both draws
        )
        if same_outcome:
            return 2 if pred_diff == real_diff else 1
        return 0

    @api.depends('match_id.state', 'match_id.home_score', 'match_id.away_score',
                 'home_score_pred', 'away_score_pred')
    def _compute_points(self):
        for prediction in self:
            match = prediction.match_id
            if match.state == 'finished':
                prediction.points = self._score(
                    prediction.home_score_pred, prediction.away_score_pred,
                    match.home_score, match.away_score,
                )
            else:
                prediction.points = 0

    @api.depends('match_id.kickoff')
    def _compute_is_locked(self):
        now = fields.Datetime.now()
        for prediction in self:
            kickoff = prediction.match_id.kickoff
            prediction.is_locked = bool(kickoff and now >= kickoff - timedelta(hours=LOCK_HOURS))

    def write(self, vals):
        # Enforce the rule: a guess can't be changed within 12h of kick-off.
        if 'home_score_pred' in vals or 'away_score_pred' in vals:
            for prediction in self:
                if prediction.is_locked:
                    raise UserError(_(
                        "Predictions for '%(match)s' are locked "
                        "(less than %(hours)s hours before kick-off)."
                    ) % {'match': prediction.match_id.name, 'hours': LOCK_HOURS})
        return super().write(vals)
