# Demo Walkthrough

The demo patient is entirely fictional. All sample prescriptions and pack images are synthetic.

## 1. Start the app

Use `make dev` (or `make docker-up` for containers). Open the frontend, then choose **Load demo patient** on the home page. To accept the clear items and propose a schedule in one call:

```bash
curl -X POST "http://localhost:8000/api/v1/demo/load?accept=true"
```

## 2. Review the extracted medicines

Open **Upload prescription** and then **Review medicines** for a demo prescription. You will see the original synthetic image, the stored OCR text, and editable items.

- The Tylenol Extra Strength item has only name, manufacturer, and timing. Use **Find details** to see knowledge base suggestions.
- The Digene syrup item has an uncertain frequency (`as directed`). It stays in review until you check or confirm it.
- Provenance chips show where each value came from.

## 3. Accept and inspect safety

The `accept=true` demo load accepts the clear items. Open **Safety checks** to see:

- Panadol and Tylenol Extra Strength sharing paracetamol (duplicate ingredient).
- Coumadin and Nuromol with a documented interaction.
- Coumadin as a narrow-therapeutic-window medicine with monitoring guidance.
- Nuromol and the recorded kidney condition producing a condition caution.
- Missing information where a product detail or regimen value is absent.

Open an issue to read its explanation, source, and Dataset_Label. Mark it reviewed with a note, then reopen it.

## 4. Review the proposed schedule

Open **Daily schedule**. The proposal has a separation conflict between Synthroid and Tums: the rule requires at least four hours, and the proposed times are closer. The scheduler does not move either dose.

Accept the proposal, then open **Dashboard** and **Medicine history**. Mark doses taken or skipped, and check the 7-day chart.

## 5. Try enrichment and language

- On an item, use **Find details** for knowledge base suggestions, **Look up online** (requires consent and a Tavily key), or **Scan the pack**.
- Open **Language settings** and switch the interface to Hindi, and instruction language to Marwari. Missing Marwari phrases fall back to Hindi with a notice.
- Open a dose card on the schedule to see the instruction card: when, food, purpose, warnings, special instructions, and the Verification_Notice.

## 6. Clean up

Delete the demo profile from the profile page. The backend deletes its prescriptions, stored files, medicines, schedules, and dose history.