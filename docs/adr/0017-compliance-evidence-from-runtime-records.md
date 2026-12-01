# ADR-0017: Compliance controls rated from runtime records, in signed evidence packs

**Status:** Accepted · **Date:** 2026-11-30

## Context

Roadmap item 7 asks for evidence for the EU AI Act, ISO/IEC 42001 and the NIST AI RMF, generated from Posterra's runtime records rather than from forms. Items 4 and 5 (policies with replay, the agent inventory) and the legal record already hold most of what an assessor asks about running AI systems.

## Decision

- **Controls as code, rated by checks over one evidence snapshot.** Each framework is a list of controls with a reference, a one-line paraphrase, the evidence sections it uses and a check. One collector reads the period's records once. Every framework is rated from that snapshot, so the three always agree on the facts.
- **Four honest outcomes plus notes.** A check returns met, partial or gap with findings in plain language. Controls about people processes Posterra can't see are "needs a note" until someone points to the evidence. Controls that also need a document (a risk procedure, impact assessments) are capped at partial until noted. Notes never override what the records say.
- **Paraphrase, don't quote.** Control titles paraphrase the framework and name the article, clause or category, so the pack stays accurate without reproducing standards text.
- **Packs are frozen, hashed and signed.** A pack stores its canonical JSON with a SHA-256 and an HMAC-SHA256 signature. The key is derived from the installation's encryption key with its own label, separate from discovery exports. Verification works on a downloaded copy, after the pack is deleted in Posterra. Making a pack verifies the whole prompt-record hash chain. The live page doesn't, to stay fast.
- **No content.** Evidence is counts, names and settings. Prompt and response text, and legal-hold matters and custodians, never enter a pack, so admins can make packs without the legal discovery role.
- **Admins and compliance officers.** Both can rate, note and make packs. Legal discovery itself stays limited to compliance officers.

## Consequences

- The ratings are only as good as the checks. Each check is short and tested, and the findings show the numbers behind the rating, so an assessor can disagree with them.
- Coverage is the runtime part of each framework. Management-system clauses and design-time documentation stay with the organisation's own GRC process. Notes link to them.
- Verifying the hash chain makes a pack slower on a very large record. It reads the chain in batches, as the integrity check in Legal discovery does.
