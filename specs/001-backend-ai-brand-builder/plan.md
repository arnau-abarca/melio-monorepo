# 001: AI Brand Builder (Backend) — Implementation Plan

**Status:** Approved
**Last updated:** 2026-12-21
**Based on:** [spec.md](spec.md) (what we build) and [solution-design.md](solution-design.md) (how we build it)
**Next document:** `tasks.md`, which will split each phase into small tasks

> **How to read this document.** Each phase says what we build, why it comes at that point, and how you can check that it works. "FR" numbers refer to the requirements in the spec, and "scenarios" to its acceptance scenarios.

---

## 1. Overview

> *In plain words:* we build in eight short phases. Each one leaves something that works and that you can try, so we find problems early.

| Phase | Result | Depends on | Size |
|---|---|---|---|
| **0. AI provider trial** | We know that Claude and Nano Banana do what we need | API accounts | Small |
| **1. Foundations and creator profiles** | The project runs, and HQ can create creators | Nothing | Medium |
| **2. Conversation and restaurant concept** | A creator chats, and HQ sees the cuisine they want | 1, and Claude access from 0 | Large |
| **3. Complete brand** | The agent proposes a full brand with menu, prices and desired earnings | 2 | Large |
| **4. Files and recipes** | Creators can upload documents, images and recipes | 3 | Medium |
| **5. Logos and images** | Accepting a concept produces logos and images | 4, and image results from 0 | Medium |
| **6. Confirmation and Melio HQ** | Creators confirm brands, and HQ filters, exports and measures | 5 | Medium |
| **7. Data deletion and readiness** | Data can be deleted, and quality is checked from start to finish | 6 | Medium |

Sizes compare the phases with each other. They are not time estimates.

```mermaid
flowchart LR
    P0[0. AI provider trial]
    P1[1. Foundations<br/>and creator profiles]
    P2[2. Conversation<br/>and restaurant concept]
    P3[3. Complete brand]
    P4[4. Files and recipes]
    P5[5. Logos and images]
    P6[6. Confirmation<br/>and Melio HQ]
    P7[7. Data deletion<br/>and readiness]
    P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7
    P0 -- Claude --> P2
    P0 -- images --> P5
```

### Milestones

| Milestone | After phase | What it proves |
|---|---|---|
| **A. The core idea works** | 2 | A creator's message becomes demand data that HQ can use |
| **B. A creator gets a brand** | 5 | The full creative experience works |
| **C. Ready for internal testing** | 7 | The whole flow works and can be measured, and data can be deleted |

---

## 2. Why this order

> *In plain words:* we start with what could go wrong and what everything else needs.

- **The uncertain part first.** We don't yet know whether Nano Banana can produce editable logos, or whether it is available in Spain. Phase 0 answers that before we build anything around it.
- **The most valuable data early.** The restaurant concept is what HQ needs to find restaurants, so it comes in the first phase with a conversation.
- **The brand before its images.** Dish images need dishes, and we only pay for images once the written concept is accepted.
- **Files before images.** Uploaded logos and generated images use the same storage.
- **Confirmation after the logo.** A brand cannot be confirmed without one.
- **Deletion after all data exists.** Deletion must cover every type of record, so it is completed once they are all in place.

Two things start in phase 2 and not at the end, because they cannot be recovered later: recording dated events, which the success metric needs, and recording the AI cost of each conversation.

---

## 3. Phases

### Phase 0. AI provider trial

**Goal:** remove the biggest uncertainties with a few small tests. This code is thrown away afterwards.

**What we do**
- Set up API access for Anthropic and Google, with monthly spending limits.
- Ask Claude for a restaurant concept in Spanish, Catalan and English.
- Ask Nano Banana for a logo and a dish image, and check whether it can provide an editable logo (SVG).
- Record the outcome in ADR 0005 (initial AI providers).

**How you check it:** you see replies in the three languages, a logo and a dish image.

**Decision at the end:** keep Nano Banana with editable logos, keep it with PNG logos, or try another image provider. If images need more work, phases 1 to 4 can continue in the meantime.

**Needed from you:** the two API accounts with billing enabled.

### Phase 1. Foundations and creator profiles

**Goal:** a project that starts with one command, with its first useful feature.

**What we build**
- The project structure, settings, local database, logs and error format
- Automated tests and code checks, which also run on every pull request
- The local stand-in for login, which refuses to run outside a local environment
- The `partners` module: HQ creates and lists creators, and creators view and correct their profile, answer the audience questions and accept the privacy notice
- ADR 0003 (SQLite for local development) and ADR 0004 (worker inside the application)

**Covers:** FR-1 to FR-3

**How you check it:** you start the application, open the `/docs` page in your browser, create a creator and correct their city.

### Phase 2. Conversation and restaurant concept

**Goal:** a creator describes an idea, and HQ sees what kind of restaurant they want.

**What we build**
- The `ai` module: conversations, streamed replies, and resuming a conversation later
- The connection to Claude, and a free test version that needs no API key
- The first version of the agent instructions
- The restaurant concept in the `brands` module: cuisine, food format, summary, city and market
- The guarantee that the agent finishes its turn if the creator leaves
- Dated events and AI cost for each conversation
- A basic HQ list, and a view of one brand with its conversation
- The first sample ideas for checking quality, focused on identifying the cuisine

**Covers:** FR-4 to FR-12. Scenarios 2 and 3.

**How you check it:** you write "a Greek-Mexican place with funny branding" and find a Greek and Mexican fusion in the HQ list. Then you write a vague idea, and the agent asks what kind of food you want to offer.

**Needed from you:** your opinion on the agent's tone and questions.

**Milestone A.**

### Phase 3. Complete brand

**Goal:** the agent turns the concept into a full brand that the creator can change.

**What we build**
- Identity, positioning, value proposition, target customer, and a menu of 4 to 8 dishes
- Indicative prices, and desired earnings for the menu or for a single dish
- Production needs: equipment, techniques and complexity
- A new version of the brand after each change
- The list of what is still missing, which guides the agent
- More sample ideas, covering complete menus and the agent's rules

**Covers:** FR-16 to FR-22. Scenario 6.

**How you check it:** you ask for a complete brand, set €1.50 per dish, change one dish and its price, and see both versions.

**Needed from you:** a review of several generated brands. This is the best moment to improve their quality.

### Phase 4. Files and recipes

**Goal:** creators can contribute what they already have.

**What we build**
- The `files` module: uploads, type and size checks, and storage
- Reading of images, PDF, Word and text files by the agent
- Recipes from messages or files, keeping the original unchanged
- Protection against hidden instructions inside files

**Covers:** FR-13 to FR-15

**How you check it:** you upload a PDF recipe and find it in the menu with its original text. Then you upload a damaged file, and the conversation continues.

### Phase 5. Logos and images

**Goal:** accepting the concept brings the brand to life visually.

**What we build**
- The action to accept a concept, available only to the creator
- The background worker, which generates images while the conversation continues
- The connection to the image provider, and a free test version
- Three logo options, one main image, one packaging image and one image per dish
- Choosing a logo, using an uploaded one, and retrying failed images
- The limit of 40 images per conversation

**Covers:** FR-23 to FR-26. Scenarios 4 and 9.

**How you check it:** you accept a concept, keep chatting while the images appear, and choose a logo. Then we simulate a failure, and you retry it.

**Needed from you:** confirming that it works from the idea to the chosen logo. Improving the style of the images belongs to the spec on fine-tuning the agent (2026-12-28).

**Milestone B.**

### Phase 6. Confirmation and Melio HQ

**Goal:** close the creator's journey and give HQ the tools to decide which restaurants to contact.

**What we build**
- Brand confirmation, with a clear list of anything missing. Confirmed brands become read-only.
- The `analytics` module: all HQ filters, including equipment and average dish price
- CSV exports of brands and creators
- The complete HQ view of a brand, with its conversation, files and versions
- The summary of concepts by cuisine and city, including unfinished ones
- The brand confirmation rate

**Covers:** FR-27 to FR-32. Scenarios 1, 5, 7 and 8.

**How you check it:** you complete the flow as creators from Barcelona and Valencia, then filter, export and open the file as a spreadsheet.

**If HQ needs results sooner,** the filters and the brand export can be moved to just after phase 3.

### Phase 7. Data deletion and readiness

**Goal:** confirm that the whole service is reliable, safe and good enough for internal testing.

**What we build**
- Deletion of all data about a creator, and automatic deletion after 12 months without activity
- A small safety check with the real Claude: hidden instructions, hateful ideas, copied brands and promises about earnings
- A review of the protections in section 10 of the solution design
- The final API contract for the future frontend
- A guide to installing, running and trying the service

**Covers:** FR-33 and FR-34. Scenario 10, and a final pass through all 10 scenarios.

**How you check it:** you delete a creator, who disappears from HQ and its exports. Then you go through the 10 scenarios with a checklist.

**Moved on 2026-12-28:** the full quality check and the choice of the Claude model now belong to a separate spec on fine-tuning the agent. Claude Opus 5.5 stays until then.

**Estimated AI cost:** under $1 for the safety check, and a few dollars for the 10 scenarios. We will ask you before running them.

**Milestone C.**

---

## 4. When a phase is finished

A phase is done when:

1. Everything listed under "What we build" works.
2. The automated tests and code checks pass, without spending money on AI.
3. You have checked the result yourself.
4. The memory bank is up to date.
5. The changes are reviewed and merged through a pull request.

We do not start the next dependent phase until the previous one is finished.

---

## 5. Work in parallel

> *In plain words:* these are not part of this build, but creators cannot be invited without them.

| Work | When it can start |
|---|---|
| Legal review: ownership, permission to use the brand, retention, privacy notice, AI providers, analysis of concepts | Now |
| Authentication and invitations spec | Now |
| Frontend and landing page spec, with the waiting list | The spec can start now. Building the chat screens can start after phase 2, using the free test versions. |
| Spec on fine-tuning the agent: how it talks, the style of the images, the full quality check and the choice of the Claude model | After phase 6, once the whole flow can be tried |
| Review of the equipment list by someone with kitchen experience | Any time before contacting restaurants |
| Company AI accounts, hosting, PostgreSQL, cloud file storage and monitoring | After phase 7 |

---

## 6. Main risks to the plan

| Risk | Phase | Response |
|---|---|---|
| Nano Banana does not meet our needs | 0, 5 | Use PNG logos or another provider. Phases 1 to 4 are not affected. |
| The agent's conversation or brands are not good enough | 2, 3 | Improve the instructions using the sample ideas and your feedback before moving on |
| A phase becomes too large | 2, 3 | Split it in `tasks.md`, starting with the smallest version you can try |
| New ideas extend the scope | All | Add them to a later spec, unless they are essential to confirming a brand or to the HQ data |
