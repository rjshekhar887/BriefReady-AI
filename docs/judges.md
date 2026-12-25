# BriefReady AI · Three-minute judge walkthrough

Use a build with the v2 API. Select **College events** to load the original message below. The button fills the input only. Click **Analyze request** to run the configured provider.

~~~text
Build a modern college event management website using React and FastAPI with PostgreSQL.

Students should be able to register for events, view schedules, and receive confirmation emails.

Administrators should be able to manage events and export participant lists.

Our maximum budget is ₹50,000, and the project must be delivered by January 30, 2027. We will provide the college logo and event information.

Do not include online payments, live video streaming, or native mobile applications.

We might need QR-based attendance tracking, but that has not been finalized.
~~~

1. Compare the stack, student and administrator features, ₹50,000 cap and deadline with the source. Find the explicit exclusion list. Payments, streaming and native apps should stay out of the checklist.
2. Select **Trace source** on the unclear QR requirement. Read the highlighted qualifier in context. Select it to return. A missing hosting decision should have no highlight.
3. Open **Review risks**. Read the weights and explanations. Follow the QR question to its answer field. Try “Maybe later” and **Regenerate brief**. The decision should stay open.
4. Replace that answer with “Yes, include QR-based attendance tracking in the initial release.” Regenerate. Inspect the new confirmation, separate client answer, unchanged highlighted sentence, Features section and checklist.
5. If asked about hosting, enter “We will provide and manage the hosting account on AWS.” Regenerate again. Compare the readiness change and remaining questions. Clear an answer and regenerate to reopen it.
6. Edit a brief line. Use **Copy complete review** in the header and paste into a plain text editor. Check the original request, evidence, submitted answers, draft labels, open risks and all 14 sections.

The captured extraction had two high-priority questions and scores of 68, 81 and 100 as they were resolved. Live extraction can vary. A score of 100 only means the rubric found no remaining risks. Never substitute the fixture for a failed live call.

## Show a blocker

Analyze “Build a website with 5 pages. The website must have 8 pages.” If both counts are extracted as conflicting, follow the critical risk to the question. Answer “5 pages” and regenerate. Confirm that the original still contains both counts.

## Mobile walkthrough

The local production build used a controlled extraction for these screenshots.

| Trace the request | Review risks | Enter answers |
| --- | --- | --- |
| ![Highlighted QR statement](screenshots/trace-390.png) | ![Two risks before regeneration](screenshots/risks-390.png) | ![Pending QR decision](screenshots/answers-390.png) |
