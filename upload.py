import json, os, base64, urllib.request, urllib.error
TOK = os.environ.get('GITHUB_TOKEN'); REPO = os.environ.get('GITHUB_REPOSITORY'); BR = os.environ.get('GITHUB_REF_NAME')
ENV = os.environ.get('ENVV', 'x'); SHA = os.environ.get('GITHUB_SHA')
H = {'Authorization': 'Bearer ' + TOK, 'Accept': 'application/vnd.github+json', 'Content-Type': 'application/json'}
def req(url, data=None, method='GET'):
    r = urllib.request.Request(url, data=data, headers=H, method=method)
    try:
        with urllib.request.urlopen(r, timeout=45) as f: return f.status, f.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, e.read().decode('utf-8', 'replace')
    except Exception as e: return -1, repr(e)
txt = open('/tmp/res.json').read() if os.path.exists('/tmp/res.json') else json.dumps({'err': 'NOOUT', 'env': ENV})
path = 'zzres/%s.json' % ENV
url = 'https://api.github.com/repos/%s/contents/%s' % (REPO, path)
body = {'message': 'zzres ' + ENV, 'content': base64.b64encode(txt.encode()).decode(), 'branch': BR}
st, b = req(url + '?ref=' + BR)
if st == 200:
    try: body['sha'] = json.loads(b)['sha']
    except Exception: pass
st, b = req(url, json.dumps(body).encode(), 'PUT')
print('PUT_CONTENTS', ENV, st, (b or '')[:200])
# check-run dual channel
out = txt if len(txt) <= 60000 else txt[:60000]
cr = {'name': 'zzres-' + ENV, 'head_sha': SHA, 'status': 'completed', 'conclusion': 'success',
      'output': {'title': 'zzres ' + ENV, 'summary': 'wif env probe result for ' + ENV, 'text': out}}
st2, b2 = req('https://api.github.com/repos/%s/check-runs' % REPO, json.dumps(cr).encode(), 'POST')
print('CHECKRUN', ENV, st2, (b2 or '')[:200])
