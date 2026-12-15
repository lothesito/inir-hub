"""Accept only well-formed, internally consistent reviewer output."""
import json
from pathlib import Path
import sys

SCHEMA = json.loads(Path(__file__).with_name('review.schema.json').read_text())


def matches(value, spec):
    kind = spec['type']
    if kind == 'object':
        if not isinstance(value, dict) or set(spec['required']) - value.keys():
            return False
        fields = spec['properties']
        return all(k in fields and matches(v, fields[k]) for k, v in value.items())
    if kind == 'array':
        return isinstance(value, list) and all(matches(item, spec['items']) for item in value)
    if kind == 'integer':
        return type(value) is int and value >= 0
    return kind == 'string' and isinstance(value, str) and ('enum' not in spec or value in spec['enum'])


def valid(review):
    if not matches(review, SCHEMA):
        return False
    if not all(review[f].strip() for f in ('summary', 'footprint', 'checked')):
        return False
    if not all(f['detail'].strip() for f in review['findings']):
        return False
    return review['verdict'] != 'ready' or all(f['severity'] == 'note' for f in review['findings'])


if __name__ == '__main__':
    try:
        response = json.load(sys.stdin)
        texts = [part['text'] for step in response['steps'] if step.get('type') == 'model_output'
                 for part in step.get('content', []) if part.get('type') == 'text']
        result = json.loads(texts[-1])
        if not valid(result):
            sys.exit(1)
        print(json.dumps(result, separators=(',', ':')))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        sys.exit(1)
