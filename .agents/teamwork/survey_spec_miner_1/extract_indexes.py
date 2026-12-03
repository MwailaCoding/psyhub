import re

with open(r'c:\Users\Ledisha\Desktop\PsychHub\database\alembic\versions\031e6e8c762e_initial_schema.py', encoding='utf-8') as f:
    text = f.read()

tables = [
    'programmes', 'modules', 'lessons', 'resources', 'resource_attachments',
    'price_history', 'publication_history', 'enrolments',
    'programme_progress', 'module_progress', 'lesson_progress',
    'users', 'user_profiles', 'professional_profiles', 'professional_authorizations',
    'payments', 'payment_allocations', 'refunds'
]

out = []
for t in tables:
    pattern = rf"op\.create_table\('{t}',(.*?)\n    \)"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        body = match.group(1)
        out.append(f"==================== TABLE: {t} ====================")
        # find columns
        cols = re.findall(r"sa\.Column\((.*?)\)", body, re.DOTALL)
        for c in cols:
            out.append(f"  COL: {' '.join(c.split())}")
        # find checks
        cks = re.findall(r"sa\.CheckConstraint\((.*?)\)", body, re.DOTALL)
        for ck in cks:
            out.append(f"  CK: {' '.join(ck.split())}")
        # find unique
        uqs = re.findall(r"sa\.UniqueConstraint\((.*?)\)", body, re.DOTALL)
        for uq in uqs:
            out.append(f"  UQ: {' '.join(uq.split())}")
        # find FKs
        fks = re.findall(r"sa\.ForeignKeyConstraint\((.*?)\)", body, re.DOTALL)
        for fk in fks:
            out.append(f"  FK: {' '.join(fk.split())}")
        # find PKs
        pks = re.findall(r"sa\.PrimaryKeyConstraint\((.*?)\)", body, re.DOTALL)
        for pk in pks:
            out.append(f"  PK: {' '.join(pk.split())}")

with open(r'c:\Users\Ledisha\Desktop\PsychHub\.agents\teamwork\survey_spec_miner_1\alembic_tables_parsed.txt', 'w', encoding='utf-8') as f:
    f.write("\n".join(out))

print("Written utf-8 parsed tables")
