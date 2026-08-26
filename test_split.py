import sqlite3, sys, re
sys.stdout.reconfigure(encoding='utf-8')
db = sqlite3.connect('D:/01GIS/DSE刷题系统/backend/dse_math.db')
md = db.execute('SELECT mineru_markdown FROM parse_cache WHERE id = 1').fetchone()[0]
db.close()

CHUNK_LIMIT = 4000

q_pattern = (
    r'\n(?=Q\s*\d{1,2}\b'
    r'|Question\s+\d{1,2}\b'
    r'|第\s*\d{1,2}\s*題'
    r'|\d{1,2}[.．]\s*)'
)
parts = re.split(q_pattern, md, flags=re.IGNORECASE)
filtered = [p.strip() for p in parts if p.strip()]

# Header merge
if len(filtered) >= 2:
    first = filtered[0]
    has_question = bool(re.search(r'(?:Q\s*\d|Question\s+\d|第\s*\d\s*題|\d{1,2}[.．])', first, re.IGNORECASE))
    if not has_question:
        filtered[1] = first + '\n\n' + filtered[1]
        filtered = filtered[1:]

# Size enforcement
merged = []
for chunk in filtered:
    if len(chunk) <= CHUNK_LIMIT:
        merged.append(chunk)
    else:
        sub_parts = chunk.split('\n---\n')
        if len(sub_parts) <= 1:
            sub_parts = chunk.split('\n\n---\n\n')
        if len(sub_parts) > 1:
            for sp in sub_parts:
                sp = sp.strip()
                if sp:
                    if len(sp) <= CHUNK_LIMIT:
                        merged.append(sp)
                    else:
                        for i in range(0, len(sp), CHUNK_LIMIT):
                            sub = sp[i:i + CHUNK_LIMIT].strip()
                            if sub:
                                merged.append(sub)
        else:
            for i in range(0, len(chunk), CHUNK_LIMIT):
                sub = chunk[i:i + CHUNK_LIMIT].strip()
                if sub:
                    merged.append(sub)

print(f'Chunks: {len(merged)}')
for i, chunk in enumerate(merged):
    q_nums = re.findall(r'(?:^|\n)\s*(?:Q\s*)?(\d{1,2})[.．]', chunk)
    q_nums = list(set(q_nums))
    preview = chunk[:60].replace('\n', '\\n')
    print(f'  Chunk {i}: {len(chunk)} chars, questions: {sorted(q_nums, key=int)[:10]}')
    print(f'    Preview: {preview}')
