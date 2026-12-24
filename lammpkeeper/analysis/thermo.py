def analyze_stage_performance(log_data):
    if log_data is None or 'stage_times' not in log_data:
        return None
    st = log_data['stage_times']
    if not st:
        return None
    return st
