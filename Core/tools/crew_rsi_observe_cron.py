"""Optional Crew Script Cron template. Copy this file to Crew's crons directory.

User must explicitly schedule/enable it in Crew's Schedule UI. NEVER installs
or enables a cron by itself. It uses no model or external API.
"""
from kiro_crew.cron_script import Skip, Report

def run(ctx):
    from kiro_byo.governance.rsi_schedule import run_once
    state=run_once()
    if state['state']=='disabled' or state['observed']==0:
        raise Skip()
    raise Report(f"BYO RSI: {state['observed']} offline candidates assessed; no models called, no approvals.")
