"""Count distinct timetable trips with a usable GPS reading and those passing the radius test."""


def verify(data, start=None, end=None, matched=None):
    if (not isinstance(data, dict) or set(data) != {'eligible', 'matched', 'start', 'end'}
            or not all(type(v) is int for v in data.values())
            or not 0 <= data['matched'] <= data['eligible']
            or not 0 < data['start'] <= data['end'] < data['start'] + 86400
            or (start is not None and start != data['start'])
            or (end is not None and end != data['end'])
            or (matched is not None and matched != data['matched'])):
        raise ValueError('Invalid GPS coverage window')
