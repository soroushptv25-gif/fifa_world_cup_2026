# Part of the FIFA World Cup 2026 prediction module.
import logging

import requests

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# --- System parameters (Settings > Technical > System Parameters) ---
# Which source to pull standings from: 'thesportsdb' (keyless) or 'football_data' (needs token).
PARAM_PROVIDER = 'worldcup.standings_provider'
# football-data.org
PARAM_FD_TOKEN = 'worldcup.standings_api_token'
PARAM_FD_URL = 'worldcup.standings_api_url'
FD_DEFAULT_URL = 'https://api.football-data.org/v4/competitions/WC/standings'
# TheSportsDB (free test key "3" works without sign-up)
PARAM_TSDB_KEY = 'worldcup.thesportsdb_key'
PARAM_TSDB_LEAGUE = 'worldcup.thesportsdb_league'
PARAM_TSDB_SEASON = 'worldcup.thesportsdb_season'
TSDB_URL = 'https://www.thesportsdb.com/api/v1/json/%s/lookuptable.php'

DEFAULT_PROVIDER = 'thesportsdb'

# A real World Cup group has 4 teams. We only overwrite a group when the
# source returns a full table, so partial/truncated free-tier responses can
# never degrade good standings (the existing data simply stays in place).
MIN_GROUP_SIZE = 4


class WorldcupGroup(models.Model):
    _name = 'worldcup.group'
    _description = 'World Cup Group'
    _order = 'code asc'

    name = fields.Char(string='Name', required=True)   # e.g. "Group A"
    code = fields.Char(string='Code', required=True)    # e.g. "A"
    standing_ids = fields.One2many('worldcup.standing', 'group_id', string='Standings')

    _unique_code = models.Constraint('unique(code)', "Group code must be unique.")

    # ------------------------------------------------------------------
    # Live refresh (called by the scheduled action, runs automatically on
    # a live server). It is provider-agnostic: pick the source with the
    # 'worldcup.standings_provider' parameter. On any failure it logs and
    # leaves the existing standings untouched, so the page never breaks.
    # ------------------------------------------------------------------
    @api.model
    def _cron_refresh_standings(self):
        params = self.env['ir.config_parameter'].sudo()
        provider = params.get_param(PARAM_PROVIDER, DEFAULT_PROVIDER)
        try:
            if provider == 'football_data':
                ok = self._refresh_from_football_data(params)
            else:
                ok = self._refresh_from_thesportsdb(params)
        except Exception as err:  # noqa: BLE001 - never let the cron crash
            _logger.warning("World Cup standings refresh failed (%s): %s", provider, err)
            return False
        if ok:
            _logger.info("World Cup standings refreshed from provider '%s'.", provider)
        return ok

    # ---- provider: TheSportsDB (keyless) ----
    def _refresh_from_thesportsdb(self, params):
        key = params.get_param(PARAM_TSDB_KEY, '3')
        league = params.get_param(PARAM_TSDB_LEAGUE, '4429')   # FIFA World Cup
        season = params.get_param(PARAM_TSDB_SEASON, '2026')
        response = requests.get(TSDB_URL % key, params={'l': league, 's': season}, timeout=20)
        response.raise_for_status()
        rows = response.json().get('table') or []
        # Group the flat table by its "strGroup" field.
        grouped = {}
        for row in rows:
            group_name = (row.get('strGroup') or '').strip()
            if group_name:
                grouped.setdefault(group_name, []).append(row)
        if not grouped:
            _logger.info("TheSportsDB returned no group-stage table for league %s/%s.", league, season)
            return False
        applied = False
        for group_name, group_rows in grouped.items():
            if len(group_rows) < MIN_GROUP_SIZE:
                continue  # incomplete table (e.g. free-tier truncation) -> keep existing
            code = group_name.replace('Group', '').strip() or group_name
            group = self._get_or_create_group(code)
            group.standing_ids.unlink()
            self.env['worldcup.standing'].create([
                self._row_from_tsdb(group, row) for row in group_rows
            ])
            applied = True
        return applied

    def _row_from_tsdb(self, group, row):
        def as_int(value):
            try:
                return int(value or 0)
            except (TypeError, ValueError):
                return 0
        team_name = row.get('strTeam') or '?'
        country = self.env['res.country'].search([('name', '=ilike', team_name)], limit=1)
        return {
            'group_id': group.id,
            'team_name': team_name,
            'country_id': country.id if country else False,
            'position': as_int(row.get('intRank')),
            'played': as_int(row.get('intPlayed')),
            'won': as_int(row.get('intWin')),
            'draw': as_int(row.get('intDraw')),
            'lost': as_int(row.get('intLoss')),
            'goals_for': as_int(row.get('intGoalsFor')),
            'goals_against': as_int(row.get('intGoalsAgainst')),
            'points': as_int(row.get('intPoints')),
        }

    # ---- provider: football-data.org (token via X-Auth-Token) ----
    def _refresh_from_football_data(self, params):
        token = params.get_param(PARAM_FD_TOKEN)
        url = params.get_param(PARAM_FD_URL, FD_DEFAULT_URL)
        if not token:
            _logger.warning(
                "World Cup standings: provider 'football_data' needs param %s; skipping.",
                PARAM_FD_TOKEN)
            return False
        response = requests.get(url, headers={'X-Auth-Token': token}, timeout=20)
        response.raise_for_status()
        payload = response.json()
        applied = False
        for block in payload.get('standings', []):
            raw_group = block.get('group') or ''
            if not raw_group or len(block.get('table', [])) < MIN_GROUP_SIZE:
                continue
            code = raw_group.replace('GROUP_', '').replace('Group', '').strip() or raw_group
            group = self._get_or_create_group(code)
            group.standing_ids.unlink()
            self.env['worldcup.standing'].create([
                self._row_from_fd(group, row) for row in block.get('table', [])
            ])
            applied = True
        return applied

    def _row_from_fd(self, group, row):
        team = row.get('team', {})
        team_name = team.get('name') or team.get('shortName') or '?'
        country = self.env['res.country'].search([('name', '=ilike', team_name)], limit=1)
        return {
            'group_id': group.id,
            'team_name': team_name,
            'country_id': country.id if country else False,
            'position': row.get('position', 0),
            'played': row.get('playedGames', 0),
            'won': row.get('won', 0),
            'draw': row.get('draw', 0),
            'lost': row.get('lost', 0),
            'goals_for': row.get('goalsFor', 0),
            'goals_against': row.get('goalsAgainst', 0),
            'points': row.get('points', 0),
        }

    def _get_or_create_group(self, code):
        group = self.search([('code', '=', code)], limit=1)
        if not group:
            group = self.create({'code': code, 'name': 'Group %s' % code})
        return group


class WorldcupStanding(models.Model):
    _name = 'worldcup.standing'
    _description = 'World Cup Group Standing'
    _order = 'group_id, position asc, points desc'

    group_id = fields.Many2one('worldcup.group', string='Group', required=True, ondelete='cascade')
    team_name = fields.Char(string='Team', required=True)
    country_id = fields.Many2one('res.country', string='Country')
    position = fields.Integer(string='Position')
    played = fields.Integer(string='Played')
    won = fields.Integer(string='Won')
    draw = fields.Integer(string='Drawn')
    lost = fields.Integer(string='Lost')
    goals_for = fields.Integer(string='Goals For')
    goals_against = fields.Integer(string='Goals Against')
    goal_diff = fields.Integer(string='Goal Difference', compute='_compute_goal_diff', store=True)
    points = fields.Integer(string='Points')

    @api.depends('goals_for', 'goals_against')
    def _compute_goal_diff(self):
        for standing in self:
            standing.goal_diff = standing.goals_for - standing.goals_against
