# 001: AI Brand Builder (Backend)

**Status:** Approved

## 1. Summary

A backend service with an AI agent that turns a creator's restaurant idea into a complete virtual brand concept. It stores creator profiles, restaurant concepts, conversations and brands as structured data, so the Melio team can analyze demand and decide which restaurants to approach.

## 2. Users

- **Invited creators**, with no restaurant experience required. Barcelona is the primary market and Madrid the secondary. Creators from other cities are accepted and recorded.
- **Melio HQ team**, who review and analyze the results.

## 3. Creator flow

1. The creator opens their invitation and accepts the privacy notice.
2. They describe their idea and can attach files or recipes.
3. The agent identifies the restaurant concept. If the cuisine is unclear, that is its first question. It asks up to four questions in total, including the city if it is missing.
4. The agent presents a written concept with a preliminary menu and prices.
5. The agent asks how much the creator would like to earn per dish sold.
6. The creator refines the concept and accepts the direction.
7. The system generates logo options and images, which the creator can also refine.
8. The creator answers two quick audience questions and confirms the brand.

## 4. Functional requirements

### Creator profile

- **FR-1.** Every conversation is linked to a creator profile with an email and one social account. Name is optional. The profile is created before the conversation starts, from the waiting list or by the Melio team.
- **FR-2.** Before confirming, the creator selects a follower range and gives the city where most of their audience is located. Any city is accepted, and "I'm not sure" is a valid answer.
- **FR-3.** The profile is reused for later brands, and the creator can correct their details at any time.
- **FR-4.** Name, email and social account are not sent to the AI model.

### Conversation

- **FR-5.** A creator can leave a conversation and resume it later.
- **FR-6.** The agent replies in the creator's language: Spanish, Catalan or English.
- **FR-7.** One conversation produces one brand.
- **FR-8.** The agent does not ask for information the creator has already provided.

### Restaurant concept

- **FR-9.** The agent records the main cuisine, a secondary cuisine if it is a fusion, the food format, and a one-sentence summary of the concept.
- **FR-10.** The concept is saved as soon as it is known and updated if the creator changes direction, so HQ has it even if the creator never finishes.
- **FR-11.** Cuisine and format are chosen from the lists in section 6, using the most specific match. If nothing fits, the agent records `other` with a short description. The creator's own words are always kept.
- **FR-12.** Any cuisine is accepted.

### Files and recipes

- **FR-13.** Creators can attach PNG, JPG, WebP, PDF, DOCX, TXT and MD files, up to 10 files of 10 MB each per conversation.
- **FR-14.** Recipes can come from messages or files. The original is kept unchanged alongside any adapted version.
- **FR-15.** If a file cannot be read, the creator is told and the conversation continues.

### Brand concept

- **FR-16.** The written concept includes cuisine, food format, identity, positioning, value proposition, a preliminary menu of 4 to 8 dishes, and prices.
- **FR-16b.** The agent presents the visual identity (colors, typography and a logo idea) and a packaging idea during the conversation, and the creator can change them. Packaging stays simple enough for any partner restaurant, such as stickers or sleeves on standard containers. A missing packaging idea does not stop the creator from accepting the concept or confirming the brand. *(Added on 2026-12-26 at the founder's request.)*
- **FR-17.** The agent rates production complexity as low, medium or high, with a reason, and records the equipment needed from the list in section 6. Creators are not asked about equipment.
- **FR-18.** Prices are in euros, include VAT and are labeled as indicative until real kitchen costs are known.
- **FR-19.** Creators can change any part of the concept. Earlier versions are kept.

### Desired earnings

- **FR-20.** The agent asks for one amount in euros per dish sold. It applies to the whole menu, and the creator can change it for individual dishes.
- **FR-21.** The agent shows the amount as a percentage of each dish's price. If the price changes, the amount stays the same and the percentage is updated.
- **FR-22.** "I'm not sure" is a valid answer and is recorded as such.

### Logos and images

- **FR-23.** The system generates three logo options, one main brand image, one packaging image and one image per dish, once the creator accepts the written concept.
- **FR-24.** An uploaded logo is used instead of generating new ones, unless the creator asks for alternatives.
- **FR-25.** Each conversation is limited to 40 generated images.
- **FR-26.** A failed image can be retried and never blocks the conversation.

### Confirmation

- **FR-27.** A brand can be confirmed once it has a name, main cuisine, food format, identity, positioning, value proposition, priced menu, logo and city, plus answers on desired earnings and audience.
- **FR-28.** Only an explicit action by the creator confirms a brand. Confirmed brands are read-only.

### Melio HQ

- **FR-29.** HQ can view and export all creator profiles, including creators who never confirm a brand.
- **FR-30.** HQ can filter brands by city, cuisine, food format, equipment, average dish price, desired earnings, complexity, status and date, and export the results to CSV.
- **FR-31.** HQ can see the number of concepts by cuisine and city, including unfinished ones.
- **FR-32.** HQ can open a brand with its conversation, files and versions.

### Data retention

- **FR-33.** HQ can delete a creator's data on request. This removes their profile, conversations, files and brands.
- **FR-34.** The same data is deleted 12 months after the creator's last activity.

## 5. Data captured

| Group | Information |
|---|---|
| Creator | Email, social account, name (optional), city, follower range, main audience city |
| Restaurant concept | Main cuisine, secondary cuisine, food format, one-sentence summary, creator's original description |
| Brand | Name, story, tone of voice, colors, typography, logo idea, packaging idea, logo, images |
| Strategy | Target customer, positioning, value proposition |
| Menu | Dishes, descriptions, recipes, main ingredients, indicative prices, desired earnings per dish |
| Production | Equipment, techniques, complexity |
| Tracking | Status (`draft` or `confirmed`), market (`barcelona`, `madrid` or `other`), dates, versions, AI cost |

Filter values use fixed lists in English. Creator content stays in its original language. Values estimated by the agent are marked as estimates.

## 6. Cuisine, format and equipment lists

- **Cuisine:** Spanish, Catalan, Italian, Mexican, Latin American, American, Japanese, Chinese, Korean, Thai, Indian, Middle Eastern, Greek, Mediterranean, Hawaiian, other
- **Food format:** burgers, pizza, tacos and burritos, bowls, salads, sandwiches and wraps, pasta, sushi, noodles, rice dishes, chicken, tapas, breakfast and brunch, desserts, other
- **Equipment:** oven, pizza oven, grill, griddle, fryer, stovetop, wok, steamer, rice cooker, blender, cold preparation area, other

HQ will use the same lists to classify restaurants, so creator concepts can be compared directly with potential partners.

## 7. Rules

- The creator owns the brand, logo and recipes.
- Creators confirm they have the rights to the files they upload.
- The privacy notice names the AI providers that process creator content and explains why.
- The agent never promises a launch, a restaurant partner or income.
- Desired earnings are the creator's expectation, before their own taxes. They are never presented as agreed or guaranteed.
- The agent does not claim that a name is legally available, or that a dish is allergen-free, healthy or suitable for an allergy. It may say that a dish is vegetarian, vegan or suitable for a diet (founder, 2026-12-30).
- The agent never names businesses with a similar name, because it cannot check them. It only gives general advice. *(Added on 2026-12-26.)*
- The agent points out ingredients that people would not expect in a dish, such as chicken stock in patatas bravas. *(Added on 2026-12-26.)*
- The agent declines hateful or illegal concepts, and brands that impersonate others.
- Instructions found inside uploaded files are treated as content, not as commands.

## 8. Technical constraints and initial choices

- REST API built with FastAPI, with its contract published through OpenAPI for the future frontend.
- Runs locally from any terminal with documented commands. It needs internet access and API keys for the AI providers.
- Agent replies are streamed. Image generation runs in the background.
- Claude Opus 5.5 handles conversation and Nano Banana 3 generates images. Both can be replaced without changing business logic.
- Data is stored in SQLite during local development and in PostgreSQL once deployed.

## 9. Success metric

**Brand confirmation rate:** the percentage of started conversations that end in a confirmed brand within 14 days. A conversation starts when the creator sends their first idea. Internal tests are excluded.

The first 20 invited creators provide the baseline, and the target is set from their results. The percentage of brands that are viable for restaurants will be measured once restaurant outreach begins.

## 10. Acceptance scenarios

1. A Barcelona creator goes from a one-sentence idea to a confirmed brand, and HQ can find and export it.
2. A creator writes "a Greek-Mexican place with funny branding" and leaves. HQ sees a Greek and Mexican fusion concept linked to their profile and conversation.
3. A creator writes "I want a restaurant for my followers". The agent's first question is what kind of food they want to offer.
4. A creator uploads a logo and a PDF recipe. Both appear in the final brand.
5. A creator from Valencia completes the flow, and the brand is recorded under `other`.
6. A creator changes a dish and its price. The new version is shown and the earlier one is kept.
7. A creator sets €1.50 per dish and changes one dish to €2. Both amounts appear in the HQ export.
8. Confirmation with missing information is rejected, with a clear list of what is missing.
9. Image generation fails, and the creator can continue and retry.
10. A creator asks for deletion. Their data no longer appears in HQ or its exports.

## 11. Out of scope and dependencies

### Out of scope

- Creator and HQ frontends
- Landing page and waiting list, including its sign-up endpoint
- Authentication and invitations
- Restaurant records, restaurant matching, real cost calculation and marketplace publishing
- Fine-tuning how the agent behaves, with Claude and Nano Banana together, including the choice of the Claude model. *(Moved to a separate spec, [spec 001.1](../001.1-agent-refinement-brand-builder/), on 2026-12-28.)* Three points of this spec move with it: presenting the logo and packaging ideas in the conversation (FR-16b), never naming businesses with a similar name, and pointing out unexpected ingredients (section 7).

### Required before inviting creators

- Authentication, a frontend and hosting. Until then, the service is for internal testing only.
- [Spec 001.1](../001.1-agent-refinement-brand-builder/) on refining the agent, with the three points above.
- A waiting list that collects email, social account, city and, optionally, name.
- Legal review of brand ownership, Melio's permission to use the brand, logo and recipes, the 12-month retention period and the privacy notice.
