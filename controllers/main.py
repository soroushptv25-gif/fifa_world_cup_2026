# Part of the FIFA World Cup 2026 prediction module.
from odoo import http
from odoo.http import request

from odoo.addons.fifa_world_cup_2026.models.footballers import FOOTBALLERS

# name (lowercased) -> canonical spelling, for validation
_FOOTBALLER_BY_KEY = {name.lower(): name for name in FOOTBALLERS}


class WorldcupSite(http.Controller):
    """Player-facing website at /worldcup.

    Shared, read-only data (matches, scoreboard, standings) is read with
    sudo() so anonymous visitors can browse. Anything that writes, or shows
    a specific player's data, requires a logged-in user (auth='user').
    """

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _player(self):
        user = request.env.user
        if user._is_public():
            return request.env['worldcup.player']
        return request.env['worldcup.player'].sudo().search(
            [('user_id', '=', user.id)], limit=1)

    def _available_nicknames(self):
        """Footballer names not yet taken by an existing player."""
        taken = {p.nickname.lower() for p in request.env['worldcup.player'].sudo().search([])}
        return [name for name in FOOTBALLERS if name.lower() not in taken]

    def _values(self, page, **extra):
        user = request.env.user
        is_public = user._is_public()
        values = {
            'page_name': page,
            'player': self._player(),
            'is_public': is_public,
            'is_admin': (not is_public) and user.has_group('base.group_system'),
            'available_nicknames': [] if is_public else self._available_nicknames(),
        }
        values.update(extra)
        return values

    # ------------------------------------------------------------------
    # pages
    # ------------------------------------------------------------------
    @http.route('/worldcup', type='http', auth='public')
    def home(self, **kw):
        Match = request.env['worldcup.match'].sudo()
        Player = request.env['worldcup.player'].sudo()
        values = self._values(
            'home',
            upcoming=Match.search([('is_upcoming_72h', '=', True)], order='kickoff asc', limit=8),
            groups=request.env['worldcup.group'].sudo().search([]),
            top_players=Player.search([], limit=5),
            player_count=Player.search_count([]),
            match_count=Match.search_count([]),
            finished_count=Match.search_count([('state', '=', 'finished')]),
        )
        return request.render('fifa_world_cup_2026.page_home', values)

    @http.route('/worldcup/matches', type='http', auth='user')
    def matches(self, **kw):
        # The prediction list mirrors the homepage "upcoming" row: same 72h window.
        matches = request.env['worldcup.match'].sudo().search(
            [('is_upcoming_72h', '=', True)], order='kickoff asc')
        player = self._player()
        preds = {p.match_id.id: p for p in player.prediction_ids} if player else {}
        return request.render('fifa_world_cup_2026.page_matches',
                              self._values('matches', matches=matches, preds=preds))

    @http.route('/worldcup/scoreboard', type='http', auth='public')
    def scoreboard(self, **kw):
        players = request.env['worldcup.player'].sudo().search([])
        return request.render('fifa_world_cup_2026.page_scoreboard',
                              self._values('scoreboard', players=players))

    @http.route('/worldcup/my-stats', type='http', auth='user')
    def my_stats(self, **kw):
        return request.render('fifa_world_cup_2026.page_mystats', self._values('mystats'))

    @http.route('/worldcup/rules', type='http', auth='public')
    def rules(self, **kw):
        return request.render('fifa_world_cup_2026.page_rules', self._values('rules'))

    # ------------------------------------------------------------------
    # actions (POST)
    # ------------------------------------------------------------------
    @http.route('/worldcup/join', type='http', auth='user', methods=['POST'])
    def join(self, nickname=None, **kw):
        # Only names from the curated footballer pool are accepted.
        canonical = _FOOTBALLER_BY_KEY.get((nickname or '').strip().lower())
        Player = request.env['worldcup.player'].sudo()
        if canonical and not self._player():
            if not Player.search([('nickname', '=ilike', canonical)], limit=1):
                Player.create({'user_id': request.env.user.id, 'nickname': canonical})
        return request.redirect('/worldcup/matches')

    @http.route('/worldcup/predict', type='http', auth='user', methods=['POST'])
    def predict(self, **post):
        player = self._player()
        if not player:
            return request.redirect('/worldcup/matches')
        Match = request.env['worldcup.match'].sudo()
        Prediction = request.env['worldcup.prediction'].sudo()
        for key in post:
            if not key.startswith('home_'):
                continue
            match_id = int(key[5:])
            match = Match.browse(match_id)
            if not match.exists() or not match.predictions_open:
                continue
            try:
                home = max(0, int(post.get('home_%s' % match_id) or 0))
                away = max(0, int(post.get('away_%s' % match_id) or 0))
            except (ValueError, TypeError):
                continue
            existing = Prediction.search(
                [('player_id', '=', player.id), ('match_id', '=', match_id)], limit=1)
            if existing:
                if not existing.is_locked:
                    existing.write({'home_score_pred': home, 'away_score_pred': away})
            else:
                Prediction.create({
                    'player_id': player.id, 'match_id': match_id,
                    'home_score_pred': home, 'away_score_pred': away,
                })
        return request.redirect('/worldcup/matches?saved=1')

    @http.route('/worldcup/bug', type='http', auth='user', methods=['POST'])
    def bug(self, summary=None, description=None, severity='medium', page_url=None, **kw):
        if summary and summary.strip():
            request.env['worldcup.bug.report'].sudo().create({
                'name': summary.strip(),
                'description': (description or '').strip(),
                'severity': severity if severity in ('low', 'medium', 'high') else 'medium',
                'page_url': page_url or '/worldcup',
                'user_id': request.env.user.id,
            })
        target = page_url or '/worldcup'
        target += ('&' if '?' in target else '?') + 'bug=1'
        return request.redirect(target)

    @http.route('/worldcup/refresh', type='http', auth='user', methods=['POST'])
    def refresh(self, **kw):
        """Admin-only: pull the latest standings and match results on demand."""
        user = request.env.user
        if not user._is_public() and user.has_group('base.group_system'):
            request.env['worldcup.match'].sudo()._import_from_source()
            request.env['worldcup.group'].sudo()._cron_refresh_standings()
        return request.redirect('/worldcup?refreshed=1')
