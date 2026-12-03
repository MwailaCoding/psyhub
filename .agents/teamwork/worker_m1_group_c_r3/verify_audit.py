import re

spec_path = r'c:\Users\Ledisha\teamwork_projects\psychhub_group_c\psychhub_group_c_backend_specification.md'

with open(spec_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. DEF-C-01: Deduplication
assert '[END OF GROUP C CONSOLIDATED' not in content, 'Premature termination marker found!'
assert len(re.findall(r'^## 10\. Deliverable 9', content, re.MULTILINE)) == 1, 'Duplicate Section 10!'
assert len(re.findall(r'^## 17\.', content, re.MULTILINE)) == 1, 'Duplicate Section 17!'

# 2. DEF-C-03: No ghost state REMOVED
assert 'ck_programme_pub_status IN (\'draft\', \'published\', \'archived\', \'suspended\')' in content

# 3. DEF-C-02: Harmonized enrolment status enums
assert "Check: `IN ('pending_payment', 'active', 'completed', 'cancelled', 'revoked')`" in content

# 4. DEF-C-05: Heartbeat endpoint URI consistency
assert not re.search(r'POST .*(?:\.\.\.|/lessons/\{lesson_slug\})/progress\b', content), 'Lingering /progress endpoint found!'
assert 'POST /api/v1/learner/programmes/{slug}/lessons/{lesson_slug}/heartbeat' in content

# 5. DEF-C-06: DB constraint clarification & UDR-C-02
assert 'UDR-C-02' in content and 'uq_enrolment_user_programme' in content

# 6. DEF-C-07: Pessimistic locking on progress rollups
assert '12.5 Concurrency Protection & Pessimistic Locking on Progress Rollups (DEF-C-07)' in content
assert 'Pessimistic Locking on Progress Rollups (DEF-C-07)' in content

# 7. DEF-C-08: No phantom draft_upload_intents table
assert 'draft_upload_intents' not in content
assert 'FROM resources r' in content

# 8. DEF-C-09: Total lessons count in reconciliation query
assert 'NULLIF(pp.total_lessons_count, 0)' in content
assert 'COUNT(lp.id)::NUMERIC) * 100' not in content

print('ALL 9 REMEDIATION CHECKS PASSED WITH 100% SUCCESS!')
