"""Extract MASTER_PROMPT_INDEX from the Gemini repo into JSON."""
import json,re,sys
src=open(sys.argv[1],encoding='utf-8').read()
i=src.find('MASTER_PROMPT_INDEX'); j=src.find('class PesV2Engine')
blk=src[i:j]

def ts_str(lit):
    """Decode a single-quoted TS string literal body."""
    return lit.replace("\\'","'").replace('\\"','"').replace('\\\\','\\')

def grab_scalar(seg,key):
    m=re.search(key+r":\s*'((?:[^'\\]|\\.)*)'",seg)
    return ts_str(m.group(1)) if m else None

def grab_array(seg,key):
    m=re.search(key+r':\s*\[',seg)
    if not m: return []
    k=m.end()-1; depth=0
    for n in range(k,len(seg)):
        if seg[n]=='[': depth+=1
        elif seg[n]==']':
            depth-=1
            if depth==0: body=seg[k+1:n]; break
    else: return []
    return [ts_str(x) for x in re.findall(r"'((?:[^'\\]|\\.)*)'",body)]

def grab_template(seg):
    m=re.search(r'templateSnippet:\s*`',seg)
    if not m: return None
    k=m.end(); n=seg.find('`',k)
    return seg[k:n]

# split into entries on the id marker
starts=[m.start() for m in re.finditer(r"\n\s*\{\s*\n\s*id: 'P-\d+'",blk)]
starts.append(len(blk))
out=[]
for a,b in zip(starts,starts[1:]):
    seg=blk[a:b]
    ig=re.search(r'interrogation:\s*\{',seg)
    igseg=seg[ig.start():] if ig else seg
    e={
      'id':grab_scalar(seg,'id'),
      'category':grab_scalar(seg,'category'),
      'stage':grab_scalar(seg,'stage'),
      'title':grab_scalar(seg,'title'),
      'component':grab_scalar(seg,'component'),
      'whatNeedsToKnow':grab_array(igseg,'whatNeedsToKnow'),
      'whatNeedsToDo':grab_array(igseg,'whatNeedsToDo'),
      'whatNeedsToProduce':grab_array(igseg,'whatNeedsToProduce'),
      'whatConnectsTo':grab_array(igseg,'whatConnectsTo'),
      'whatCanStopIt':grab_array(igseg,'whatCanStopIt'),
      'whatHappensNext':grab_array(igseg,'whatHappensNext'),
      'rules':grab_array(seg,'rules'),
      'gates':grab_array(seg,'gates'),
      'failurePaths':grab_array(seg,'failurePaths'),
      'templateSnippet':grab_template(seg),
    }
    out.append(e)
json.dump(out,open(sys.argv[2],'w',encoding='utf-8'),indent=1,ensure_ascii=False)
# integrity report
print('entries:',len(out))
bad=[]
for e in out:
    for k,v in e.items():
        if v in (None,[],''): bad.append((e['id'],k))
print('empty fields:',bad or 'none')
for e in out:
    print(f"  {e['id']}  {e['stage']:20} know={len(e['whatNeedsToKnow'])} do={len(e['whatNeedsToDo'])} "
          f"prod={len(e['whatNeedsToProduce'])} stop={len(e['whatCanStopIt'])} next={len(e['whatHappensNext'])} "
          f"rules={len(e['rules'])} gates={len(e['gates'])} fail={len(e['failurePaths'])} tmpl={len(e['templateSnippet'] or '')}b")
