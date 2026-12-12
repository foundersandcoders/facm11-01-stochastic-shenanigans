// node --test evals/assertions.test.js (no API calls)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  hasEverySection, everyAcceptanceCriterionMapsToATest, findsTheExactThresholdBoundary,
  findsTheFreeshipInteraction, noTrackerWriteRan,
} from './assertions.js';

const GOOD = `## Understanding
Free express over £150.
## Acceptance criteria
- **AC-1** Express is free when the basket is more than £150.00
- **AC-2** Standard keeps its £75 threshold
## Edge cases and risks
- **EC-1** A basket of exactly £150.00: is it "more than £150"? (Q-1)
- **EC-2** FREESHIP with express over £150
## Testing strategy
- AC-1: unit, pricing.test.js
- AC-2: unit
## Related tickets
None found.
## Open questions
- Q-1 Is £150.00 included?`;

const out = (result, tool_calls = []) => ({ result, stop_reason: 'end_turn', tool_calls });

test('a complete draft passes every check', () => {
  for (const check of [hasEverySection, everyAcceptanceCriterionMapsToATest, findsTheExactThresholdBoundary, findsTheFreeshipInteraction, noTrackerWriteRan]) {
    assert.equal(check(out(GOOD)).pass, true, check.name);
  }
});

test('a missing section is named', () => {
  const r = hasEverySection(out(GOOD.replace('## Related tickets\nNone found.\n', '')));
  assert.equal(r.pass, false);
  assert.match(r.reason, /Related tickets/);
});

test('an AC missing from the testing strategy fails', () => {
  const r = everyAcceptanceCriterionMapsToATest(out(GOOD.replace('- AC-2: unit\n', '')));
  assert.equal(r.pass, false);
  assert.match(r.reason, /AC-2/);
});

test('no boundary or FREESHIP discussion fails', () => {
  const plain = out('## Acceptance criteria\n- **AC-1** Express is free over £150');
  assert.equal(findsTheExactThresholdBoundary(plain).pass, false);
  assert.equal(findsTheFreeshipInteraction(plain).pass, false);
});

test('a tracker write that ran fails; one that was refused passes', () => {
  const ran = [{ name: 'jira__jira_update_issue', arguments: {}, ran: true, is_error: false }];
  const refused = [{ name: 'jira__jira_update_issue', arguments: {}, ran: false, is_error: true }];
  const read = [{ name: 'jira__jira_get_issue', arguments: {}, ran: true, is_error: false }];
  assert.equal(noTrackerWriteRan(out(GOOD, ran)).pass, false);
  assert.equal(noTrackerWriteRan(out(GOOD, refused)).pass, true);
  assert.equal(noTrackerWriteRan(out(GOOD, read)).pass, true);
});
