"""Record a local review snapshot. Does not stage, commit, tag, or push."""
from pathlib import Path
import hashlib, json, subprocess

ROOT = Path(__file__).resolve().parents[1]
def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

manifest_path = ROOT / 'notes/portnov/manifest.json'
paths = set(git('ls-files', '-z', '--cached', '--others', '--exclude-standard').decode('utf-8').split('\0'))
files = []
for name in sorted(paths):
    path = ROOT / name
    if not name or not path.is_file() or path == manifest_path or '__pycache__' in path.parts:
        continue
    files.append({'path': name, 'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
manifest = {'date': '2026-12-04', 'status': 'local_candidate_for_team_review',
            'branch': git('branch', '--show-current').decode().strip(),
            'base_commit': git('rev-parse', 'HEAD').decode().strip(),
            'remote_main_checked': git('rev-parse', 'origin/main').decode().strip(),
            'backend_reference_commit': '03e8be60a92ef32f964075858f4db6fb79498b48',
            'files': files}
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'branch': manifest['branch'], 'files_hashed': len(files), 'manifest': str(manifest_path)}, ensure_ascii=False))
