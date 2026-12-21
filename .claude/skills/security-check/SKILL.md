---
name: security-check
description: Use before finishing any change to API routes, sign-in, uploads, user input, AI prompts, settings, dependencies or deployment, and when asked for a security review.
---

# Security check

Review the diff against this list. Report each problem as: file and line, what an attacker could
do, and the smallest fix. Don't list things that are fine.

1. **Ownership.** Every route uses `get_current_user`, and every query filters by that user's id.
   Never trust a user id from the request. Someone else's item returns 404, not 403.
2. **Input.** Everything from outside has a type and a maximum size. Uploads are checked for type
   and size, and their filenames are never used as paths.
3. **Cost.** Anything that calls AI or speech has a per-user limit.
4. **Output.** Text from users or AI is escaped. Treat any use of `dangerouslySetInnerHTML` as a
   bug until proven safe.
5. **Prompts.** Documents and goals are data, never instructions. AI output can't choose ids,
   users or actions without a check in code.
6. **Secrets.** None in code, logs, errors or git. Anything starting with `NEXT_PUBLIC_` is public.
7. **Errors.** Users see a plain message. Details go to the logs, without document text or emails.
8. **Dependencies.** After adding or updating one, run `pip-audit` or `npm audit`.

For items 1 to 3, add a test that tries the attack and expects it to be refused.
