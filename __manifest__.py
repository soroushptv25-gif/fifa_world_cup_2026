{
    'name': 'FIFA World Cup 2026',
    'version': '1.1.0',
    'category': 'Marketing/Games',
    'summary': 'Predict World Cup match scores, earn points, climb the scoreboard.',
    'description': """
FIFA World Cup 2026 — Prediction Game
=====================================

A fun engagement game for app users:

* Players predict the score of upcoming World Cup matches.
* Predictions lock 12 hours before kick-off.
* Scoring: exact 3 / winner+difference 2 / winner 1 / wrong 0.
* Live scoreboard, per-player stats, and external group standings.
* Player-facing website at /worldcup.
""",
    'author': 'Soroush',
    'website': 'https://github.com/',
    'depends': ['base', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'views/worldcup_match_views.xml',
        'views/worldcup_prediction_views.xml',
        'views/worldcup_player_views.xml',
        'views/worldcup_group_views.xml',
        'views/worldcup_bug_report_views.xml',
        'views/worldcup_website_templates.xml',
        'views/worldcup_menus.xml',
        'data/ir_cron.xml',
    ],
    'demo': [
        'demo/worldcup_demo.xml',
        'demo/worldcup_groups_demo.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'fifa_world_cup_2026/static/src/css/worldcup.css',
            'fifa_world_cup_2026/static/src/js/worldcup.js',
        ],
    },
    'application': True,
    'installable': True,
    'license': 'LGPL-3',
}
