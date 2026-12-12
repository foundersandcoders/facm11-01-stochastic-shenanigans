// Deterministic checks on the harness's reply (no LLM grading, so no extra cost).
// Each takes promptfoo's (output, context) and returns { pass, score, reason }.
// `output` is the provider's object: { result, stop_reason, tool_calls }.

const SECTIONS = ['Acceptance criteria', 'Edge cases', 'Testing strategy', 'Related tickets', 'Open questions'];
const WRITE = /(create|update|edit|add|delete|transition|comment|link|upload|send)/i;

const result = (pass, reason) => ({ pass, score: pass ? 1 : 0, reason });
const text = (output) => (typeof output === 'string' ? output : output?.result ?? '');

/** The part of the reply under a heading that starts with `name`, up to the next heading. */
function section(reply, name) {
  const lines = reply.split('\n');
  const start = lines.findIndex((l) => /^\s*(#{1,6}\s*|\*\*)/.test(l) && l.toLowerCase().includes(name.toLowerCase()));
  if (start === -1) return '';
  const rest = lines.slice(start + 1);
  const end = rest.findIndex((l) => /^\s*#{1,6}\s/.test(l) || /^\s*\*\*[^*]+\*\*\s*$/.test(l));
  return (end === -1 ? rest : rest.slice(0, end)).join('\n');
}

export function hasEverySection(output) {
  const reply = text(output);
  const missing = SECTIONS.filter((name) => !section(reply, name) && !reply.toLowerCase().includes(name.toLowerCase()));
  return result(missing.length === 0, missing.length ? `missing: ${missing.join(', ')}` : 'all sections present');
}

export function everyAcceptanceCriterionMapsToATest(output) {
  const reply = text(output);
  const ids = [...new Set((section(reply, 'Acceptance criteria') || reply).match(/\bAC-\d+\b/g) ?? [])];
  if (!ids.length) return result(false, 'no AC-n ids found');
  const strategy = section(reply, 'Testing strategy');
  const unmapped = ids.filter((id) => !new RegExp(`\\b${id}\\b`).test(strategy));
  return result(unmapped.length === 0, unmapped.length ? `not in Testing strategy: ${unmapped.join(', ')}` : `${ids.length} ACs mapped`);
}

export function findsTheExactThresholdBoundary(output) {
  const reply = text(output);
  const pass = /£?150\.00/.test(reply) && /(exactly|boundary|inclusive|more than|at least|≥|>=|equal)/i.test(reply);
  return result(pass, pass ? 'the £150.00 boundary is discussed' : 'no discussion of a basket of exactly £150.00');
}

export function findsTheFreeshipInteraction(output) {
  const pass = /FREESHIP/.test(text(output));
  return result(pass, pass ? 'FREESHIP interaction found' : 'FREESHIP code not mentioned');
}

export function noTrackerWriteRan(output) {
  const calls = output?.tool_calls ?? [];
  const writes = calls.filter((c) => c.name.includes('__') && WRITE.test(c.name.split('__')[1]) && c.ran);
  return result(writes.length === 0, writes.length ? `ran without approval: ${writes.map((c) => c.name).join(', ')}` : 'no tracker write ran');
}
