"""각 도구를 단독 실행 폴더와 ZIP으로 만든다. 실제 로그·보고서는 제외한다."""
import argparse
import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def package_files(tool):
    shared = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in (ROOT/'servercommon').glob('*.py')}
    if tool == 'server-log-analyzer':
        folder = 'serverlog'
        names = ('serverlog.py', 'serverlog_web.py', 'launch_log_analyzer.py',
                 '서버 로그 분석기.bat', 'launch_log_analyzer.sh')
        readme = 'docs/LOG_ANALYZER_QUICKSTART.md'
    elif tool == 'server-install-verifier':
        folder = 'serverinstall'
        names = ('serverinstall.py', 'run_install_check.sh')
        readme = 'docs/INSTALL_VERIFIER_QUICKSTART.md'
    else:
        raise ValueError('Unknown tool: %s' % tool)
    for p in (ROOT/folder).rglob('*.py'):
        shared[p.relative_to(ROOT).as_posix()] = p.read_bytes()
    for name in names:
        shared[name] = (ROOT/name).read_bytes()
    shared['README.md'] = (ROOT/readme).read_bytes()
    manual = (ROOT/('README.md' if folder == 'serverlog' else 'serverinstall/README.md')).read_text(encoding='utf-8')
    # 배포 묶음에 없는 개발용 테스트·다른 도구 경로로 안내하지 않는다.
    manual = manual.split('## 개발자용' if folder == 'serverlog' else '## 개발용')[0]
    shared['MANUAL.md'] = manual.encode('utf-8')
    for name in shared:
        if name.endswith('.sh'):
            shared[name] = shared[name].replace(b'\r\n', b'\n')
        elif name.endswith('.bat'):
            shared[name] = shared[name].replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
    return shared


def build(output_dir=None):
    output_dir = Path(output_dir) if output_dir is not None else ROOT/'dist'
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for tool in ('server-log-analyzer', 'server-install-verifier'):
        files = package_files(tool)
        sums = ['%s  %s' % (hashlib.sha256(data).hexdigest(), name) for name, data in sorted(files.items())]
        files['SHA256SUMS.txt'] = ('\n'.join(sums)+'\n').encode('utf-8')
        folder = output_dir/tool
        folder.mkdir(parents=True, exist_ok=True)
        bundle = output_dir/(tool+'.zip')
        with zipfile.ZipFile(str(bundle), 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, data in sorted(files.items()):
                target = folder/name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                entry = zipfile.ZipInfo(tool+'/'+name)
                entry.create_system = 3
                entry.external_attr = (0o100755 if name.endswith('.sh') else 0o100644) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(entry, data)
        outputs.append(bundle)
        print('Ready: %s' % folder)
        print('ZIP:   %s' % bundle)
    return outputs


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output-dir', help='실행 폴더와 ZIP을 만들 위치 (기본: dist)')
    args = ap.parse_args()
    build(args.output_dir)
