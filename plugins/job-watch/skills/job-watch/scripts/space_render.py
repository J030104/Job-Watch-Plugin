"""Native Space blocks from saved canonical records; no storage or network client."""
import html
import json
import re
import string
import preferences
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
BLUEPRINT=json.loads((Path(__file__).resolve().parents[1]/"references/space.json").read_text())
CATEGORIES=("符合條件","待核對","不符合")

def checked(value):
    if value is True or value in ("__YES__","是"):
        return True
    if value is False or value is None or value in ("__NO__","否",""):
        return False
    raise ValueError("Use 是 or 否 for manual controls")

def usable_url(value):
    try:
        parts=urlsplit(value or "")
        return parts.scheme in {"https","http"} and bool(parts.hostname) and not parts.username and not parts.password
    except ValueError:
        return False

def effective(props):
    if props.get("職缺狀態")=="已關閉":
        return "不符合"
    reviewed=checked(props.get("已自行核對"))
    if reviewed and not checked(props.get("符合我的條件")):
        return "不符合"
    if not reviewed and props.get("條件評估")=="不符合":
        return "不符合"
    if props.get("職缺狀態")!="開放" or not usable_url(props.get("職缺連結")):
        return "待核對"
    if reviewed:
        return "符合條件"
    value=props.get("條件評估")
    if value not in CATEGORIES:
        raise ValueError("Resolve the source-backed classification")
    return value

def primary(row):
    p=row["properties"]
    return checked(p.get("納入名單")) and p.get("市場類別")=="主要"

def cell(value):
    return str(value if value is not None else "").replace("\\","\\\\").replace("|","\\|").replace("\n"," ").replace("\r"," ")

def link(label,url):
    if not isinstance(url,str) or not usable_url(url) or any(c in url for c in "\r\n)"):
        raise ValueError("Use actual returned Page or verified posting URLs")
    return "["+cell(label).replace("[","\\[").replace("]","\\]")+"]("+url+")"

def table(headers,rows):
    lines=["| "+" | ".join(headers)+" |","| "+" | ".join("---" for _ in headers)+" |"]
    lines+=["| "+" | ".join(row)+" |" for row in rows]
    return "\n".join(lines)

def compact_step(value,limit=48):
    """Short projection text; the canonical record and detail keep full wording."""
    text=re.sub(r"\s+"," ",str(value if value is not None else "")).strip()
    return text if len(text)<=limit else text[:limit-1]+"…"

def current_next_step(props):
    """Current display guidance; never rewrite the saved AI recommendation."""
    if props.get("職缺狀態")=="已關閉":
        return "已確認下架；保留紀錄與個人筆記。"
    if checked(props.get("已自行核對")) and not checked(props.get("符合我的條件")):
        return "已依人工判斷排除；保留紀錄，待本人變更決定再評估。"
    if effective(props)=="不符合":
        return "保留排除紀錄；僅在條件或來源證據變更時再評估。"
    return props.get("建議下一步","")

def listing(records):
    rows=[]
    for r in records:
        p=r["properties"]
        rows.append([cell(p.get("國別")),link(p["職缺"],r["page_url"]),cell(p.get("公司")),
                     link("原始職缺",p["職缺連結"]) if usable_url(p.get("職缺連結")) else "來源待核對",cell(p.get("符合度","")),effective(p),
                     cell(compact_step(current_next_step(p)))])
    return table(["國家","職位","公司","來源連結","符合度","目前分類","下一步"],rows) if rows else "目前沒有此分類的職缺。"

def table_layout_operations(page_snapshot):
    """Guard native table widths using the exact current Page snapshot."""
    widths={"設定":130,"值":560,"國家":56,"職位":172,"公司":88,
            "來源連結":88,"符合度":72,"目前分類":88,"下一步":120,
            "追蹤進度":80,"追蹤狀態":80,"已自行核對":88,"符合我的條件":112,"個人筆記":176,
            "項目":130,"來源事實／核對事項":560,"市場範圍":200,
            "範圍":88,"已保存":72,"本次來源覆蓋":468}
    operations=[]
    for block in page_snapshot["content"]["blocks"]:
        text=block["markdown"]
        if not text.startswith("|"):
            continue
        headers=[v.strip() for v in text.splitlines()[0].strip()[1:-1].split("|")]
        sizes=[widths.get(v,120) for v in headers]
        if headers==["國家","職位","公司","來源連結","符合度","目前分類","下一步"]:
            sizes=[56,152,112,88,72,88,116]
        if len(headers)==2:
            sizes=[130,560]
        desired={"layout":"normal","tableWidths":[sizes]}
        if all(block.get("metadata",{}).get(k)==v for k,v in desired.items()):
            continue
        operations.append({"op":"set_block_metadata","block_id":block["id"],
                           "expected_hash":block["hash"],"metadata":desired})
    return operations


def sorted_records(records):
    return sorted(records,key=lambda r:r["properties"].get("date:首次發現:start",""),reverse=True)

def queue_listing(records):
    """Fresh classification/all-job queues show newest discoveries first."""
    return listing(sorted_records(records))

def validate_child_blocks(name,blocks):
    """Reject duplicate native titles in newly authored child projections."""
    if name not in BLUEPRINT["children"] or not isinstance(blocks,list) or not all(isinstance(b,str) for b in blocks):
        raise ValueError("Use a blueprint child name and complete Markdown blocks")
    for block in blocks:
        fence=None
        for line in block.splitlines():
            stripped=line.strip()
            marker=re.match(r"^("+re.escape(chr(96))+r"{3,}|~{3,})",stripped)
            if marker:
                token=marker[1]
                if fence is None:
                    fence=token
                elif token[0]==fence[0] and len(token)>=len(fence):
                    fence=None
                continue
            if fence is not None:
                continue
            heading=re.match(r"^#{1,6}\s+(.+)$",stripped)
            if heading and re.sub(r"\s+#+\s*$","",heading[1]).strip()==name:
                raise ValueError("The native child Page title must not be repeated as a body heading")
    return blocks

def child_page_blocks(name,records,root_url,observed_at,history_blocks=None):
    """Canonical child body builder; the host owns the native Page title."""
    root_link=link("返回Job Watch首頁",root_url)
    cohort=[r for r in records if primary(r)]
    if name in CATEGORIES:
        blocks=[queue_listing([r for r in cohort if effective(r["properties"])==name])]
    elif name=="最新找到":
        blocks=[queue_listing(sorted_records(cohort)[:6])]
    elif name=="最近下架":
        closed=closed_recently(records,observed_at)
        blocks=[listing(closed) if closed else "最近7天沒有已確認下架的職缺；讀取失敗不視為下架。"]
    elif name=="全部職缺":
        exploratory=[r for r in records if checked(r["properties"].get("納入名單")) and r["properties"].get("市場類別")=="探索"]
        blocks=["# 主要市場",queue_listing(cohort),"# 探索市場",queue_listing(exploratory)]
    elif name=="我的追蹤":
        blocks=["請在首頁唯一的我的追蹤表格修改狀態、核對與筆記。"]
    elif name=="偏好設定":
        blocks=["首頁偏好設定同時保留表格設定及文字描述；請在同一來源編輯。"]
    elif name=="執行紀錄":
        blocks=list(history_blocks) if history_blocks is not None else ["尚無已完成的執行紀錄。"]
    else:
        raise ValueError("Use an exact blueprint child name")
    return validate_child_blocks(name,[root_link]+blocks)

def summary(records):
    if len({r["page_url"] for r in records})!=len(records):
        raise ValueError("Duplicate canonical job Pages")
    counts={c:0 for c in CATEGORIES}
    for r in records:
        if primary(r):
            counts[effective(r["properties"])]+=1
    return counts

def closed_recently(records,observed_at):
    end=datetime.fromisoformat(observed_at.replace("Z","+00:00"))
    if end.tzinfo is None:
        raise ValueError("Evidence time needs its actual UTC offset")
    begin=end-timedelta(days=7)
    result=[]
    for r in records:
        p=r["properties"]; value=p.get("date:下架確認:start")
        if not primary(r) or p.get("職缺狀態")!="已關閉" or not value:
            continue
        at=datetime.fromisoformat(value.replace("Z","+00:00"))
        if at.tzinfo is None:
            at=at.replace(tzinfo=timezone.utc)
        if begin<=at<=end:
            result.append(r)
    return sorted(result,key=lambda r:r["properties"]["date:下架確認:start"],reverse=True)

def note_cell(value,markup=None):
    value="" if value is None else str(value)
    if markup is not None:
        if not isinstance(markup,str) or "\n" in markup or "\r" in markup:
            raise ValueError("Retain one canonical native note cell")
        if read_note(markup.replace("\\|","|"))!=value:
            raise ValueError("Note text and rendering metadata differ; reread tracking")
        return markup
    if not value:
        return ""
    return '<pre><code class="language-text">'+html.escape(str(value)).replace("|","&#124;").replace("\n","&#10;").replace("\r","&#13;")+'</code></pre>'

def native_note_text(value):
    """Decode Markdown punctuation escapes separately from HTML entities."""
    pieces=re.split(r"\\(["+re.escape(string.punctuation)+"])",value)
    return "".join(html.unescape(part) if index%2==0 else part
                   for index,part in enumerate(pieces))

def read_note(value):
    matched=re.fullmatch(r'<pre><code(?: class="language-text")?>([\s\S]*)</code></pre>',value)
    if matched:
        if "<" in matched[1]:
            raise ValueError("Only escaped text is supported inside a code note")
        return html.unescape(matched[1])
    if value.startswith("<p>"):
        parts=re.findall(r"<p>([\s\S]*?)</p>",value)
        if "".join("<p>"+part+"</p>" for part in parts)!=value:
            raise ValueError("Unsupported rich note structure; preserve it for reconciliation")
        if any("<" in part or "![" in part for part in parts):
            raise ValueError("Retain supported text paragraphs, not active note markup")
        return "\n".join(native_note_text(part) for part in parts)
    if "![" in value:
        raise ValueError("Embedded media is not a plain note")
    if "<" in value:
        raise ValueError("Unsupported rich note structure; preserve it for reconciliation")
    return native_note_text(value)

def tracking(records):
    groups={True:[],False:[]}
    for r in sorted_records(records):
        p=r["properties"]
        if not checked(p.get("納入名單")):
            continue
        source=link("來源",p["職缺連結"]) if usable_url(p.get("職缺連結")) else "來源待核對"
        job_link=link(p["職缺"],r["page_url"])+" · "+source
        groups[effective(p)!="不符合"].append([cell(p.get("國別")),job_link,
            cell(p.get("追蹤進度","未檢視")),"是" if checked(p.get("已自行核對")) else "否",
            "是" if checked(p.get("符合我的條件")) else "否",note_cell(p.get("個人筆記",""),r.get("tracking_note_markup"))])
    return "# 目前追蹤\n\n"+table(BLUEPRINT["tracking_columns"],groups[True])+"\n\n# 其他紀錄\n\n"+table(BLUEPRINT["tracking_columns"],groups[False])

def read_tracking(markdown,records):
    known={r["page_url"]:r for r in records}; found={}
    for line in markdown.splitlines():
        if not line.startswith("|") or "](" not in line:
            continue
        columns=re.split(r"(?<!\\)\|",line.strip()[1:-1])
        if len(columns)!=6:
            raise ValueError("Read the full six-column canonical tracking table")
        raw_note=columns[5].strip()
        columns=[v.strip().replace("\\|","|").replace("\\\\","\\") for v in columns[:5]]
        match=re.search(r"\]\((https://[^)]+)\)",columns[1])
        if not match or match[1] not in known or match[1] in found:
            raise ValueError("Unknown or duplicate job identity; preserve the table")
        if columns[2] not in BLUEPRINT["tracking_statuses"]+["待考慮"]:
            raise ValueError("Unknown manual tracking stage")
        checked(columns[3]); checked(columns[4])
        found[match[1]]={"追蹤進度":columns[2],"已自行核對":columns[3],
                        "符合我的條件":columns[4],"個人筆記":read_note(raw_note.replace("\\|","|")),
                        "_note_cell_markup":raw_note}
    expected={url for url,r in known.items() if checked(r["properties"].get("納入名單"))}
    if set(found)!=expected:
        raise ValueError("Incomplete tracking inventory; do not overwrite manual fields")
    return found

def preserve_tracking(records,manual):
    result=[]; allowed={"追蹤進度","已自行核對","符合我的條件","個人筆記","_note_cell_markup"}
    for r in records:
        changes=dict(manual.get(r["page_url"],{}))
        if set(changes)-allowed:
            raise ValueError("Only canonical manual fields may be overlaid")
        markup=changes.pop("_note_cell_markup",r.get("tracking_note_markup"))
        properties={**r["properties"],**changes}
        following={**r,"properties":properties}
        if markup is not None:
            note_cell(properties.get("個人筆記",""),markup)
            following["tracking_note_markup"]=markup
        result.append(following)
    return result

def root_blocks(records,pages,observed_at,preference_properties):
    """Fresh root owns tracking and both preference modes; children only link here."""
    reconciled=preferences.reconcile(preference_properties,[])
    counts=summary(records); ordered=sorted_records([r for r in records if primary(r)])
    closed=closed_recently(records,observed_at)
    tracking_blocks=tracking(records).split("\n\n")
    tracking_blocks[0]="# 我的追蹤"
    tracking_blocks=["## 保留排除紀錄" if b=="# 其他紀錄" else b for b in tracking_blocks]
    settings=table(["設定","值"],[[cell(field),cell(reconciled["structured"].get(field,""))]
                                for field in preferences.FIELDS])
    blocks=tracking_blocks+[
            "# 職缺總覽",
            table(["符合條件","待核對","不符合","合計"],[[str(counts[c]) for c in CATEGORIES]+[str(sum(counts.values()))]]),
            "資料時間："+cell(observed_at)+"。修改追蹤或條件後，執行 Job Watch 更新分類、清單與圖表。",
            "# 最新找到",listing(ordered[:6]),"# 最近下架",
            listing(closed) if closed else "最近 7 天沒有已確認下架的職缺；讀取失敗不視為下架。",
            "# 偏好設定","## 表格設定",settings,"## 文字描述",reconciled["original_prose"],"# 職缺清單"]
    return blocks+[link(n,pages[n]["url"]) for n in BLUEPRINT["navigation"]]


def overview_html(counts,observed_at):
    if set(counts)!=set(CATEGORIES) or any(type(v) is not int or v<0 for v in counts.values()):
        raise ValueError("Chart values must be verified queue counts")
    total=sum(counts.values()); stop=0; stops=[]; legend=[]
    for index,category in enumerate(CATEGORIES,1):
        color="var(--viz-series-"+str(index)+")"
        size=counts[category]/total*100 if total else 0
        stops.append(color+" "+str(stop)+"% "+str(stop+size)+"%"); stop+=size
        legend.append('<li><i style="background:'+color+'"></i>'+category+' <b>'+str(counts[category])+'</b></li>')
    gradient="conic-gradient("+",".join(stops)+")" if total else "var(--muted)"
    style="#job-watch-overview{color:var(--foreground);font:inherit}#job-watch-overview .jw-wrap{display:flex;align-items:center;justify-content:center;gap:calc(var(--font-size-base)*2);flex-wrap:wrap}#job-watch-overview .jw-ring{width:210px;height:210px;border-radius:50%;background:"+gradient+";display:grid;place-items:center}#job-watch-overview .jw-center{width:150px;height:150px;background:var(--background);border-radius:50%;display:grid;place-content:center;text-align:center}#job-watch-overview ul{list-style:none;margin:0;padding:0}#job-watch-overview li{display:flex;align-items:center;gap:10px;margin:16px 0}#job-watch-overview li b{margin-left:16px}#job-watch-overview i{width:12px;height:12px;border-radius:3px}#job-watch-overview footer{text-align:center;margin-top:16px}@media(max-width:450px){#job-watch-overview .jw-wrap{gap:10px}#job-watch-overview .jw-ring{width:180px;height:180px}#job-watch-overview .jw-center{width:130px;height:130px}}"
    labels=html.escape("、".join(c+" "+str(counts[c]) for c in CATEGORIES))
    return '<style>'+style+'</style><div id="job-watch-overview" data-total="'+str(total)+'"><div class="jw-wrap" role="img" aria-label="'+labels+'"><div class="jw-ring"><div class="jw-center"><span class="viz-stat-value">'+str(total)+'</span><span>主市場職缺</span></div></div><ul>'+"".join(legend)+'</ul></div><footer class="text-small text-muted">資料時間 '+html.escape(observed_at)+' · 執行 Job Watch 後更新</footer></div>'
