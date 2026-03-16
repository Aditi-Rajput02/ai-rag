import ast, sys

files = [
    'backend/app.py',
    'backend/agentic_pipeline.py',
]

all_ok = True
for f in files:
    try:
        with open(f, encoding='utf-8') as fh:
            src = fh.read()
        ast.parse(src)
        print(f'OK  {f}')
    except SyntaxError as e:
        print(f'SYNTAX ERROR in {f}: {e}')
        all_ok = False
    except Exception as e:
        print(f'ERROR reading {f}: {e}')
        all_ok = False

sys.exit(0 if all_ok else 1)
