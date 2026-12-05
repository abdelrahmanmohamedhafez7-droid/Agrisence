import json, pathlib, sys
src = pathlib.Path(sys.argv[1]); dst = pathlib.Path(sys.argv[2])
if not src.is_file():
    sys.stderr.write('input log missing\n'); sys.exit(2)
text = src.read_text(errors='replace')
if not text.strip():
    sys.stderr.write('input log empty\n'); sys.exit(3)
dst.write_text(json.dumps({'logged_lines': len(text.splitlines()), 'source': src.name}, indent=2) + chr(10))
sys.exit(0)
