import argparse
import json
import sys
from . import InputError, check_document

class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f'input error: {message}\n')

def main():
    parser = Parser()
    parser.add_argument('--json', action='store_true')
    parser.add_argument('files', nargs='+')
    args = parser.parse_args()
    findings = []
    certificates = 0
    try:
        for path in args.files:
            with open(path, encoding='utf-8') as stream:
                doc = json.load(stream)
            findings.extend(check_document(doc, path))
            certificates += len(doc['certificates'])
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        print(f'input error: {str(exc).replace(chr(10), " ")}', file=sys.stderr)
        return 2
    summary = dict(files=len(args.files), certificates=certificates, errors=0, warnings=0, infos=0)
    for f in findings:
        summary[{'error': 'errors', 'warning': 'warnings', 'info': 'infos'}[f['severity']]] += 1
    if args.json:
        print(json.dumps(dict(findings=findings, summary=summary)))
    else:
        for f in findings:
            print(f"{f['file']}:{f['id']} {f['check']} {f['severity']}: {f['message']}")
    return 1 if summary['errors'] else 0

if __name__ == '__main__':
    sys.exit(main())
