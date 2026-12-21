# Requirements Document

## Introduction

MediSaathi – Smart Medication Clarity Assistant is a web application that supports SDG 3 (Good Health and Well-Being). It helps polypharmacy patients, especially older adults, and their caregivers turn several fragmented prescriptions from different doctors into one understandable daily medication routine in English, Hindi, or Marwari.

MediSaathi accepts prescription images and PDFs, extracts text with OCR, structures the text with an LLM, and lets a person review and correct every extracted value. It maps brand names to active ingredients, runs a deterministic rule-based safety check, explains instructions in the preferred language, proposes a daily schedule, and tracks reminders and dose history.

### Scope and Assumptions

- MediSaathi is a one-day-build MVP that runs on a single machine. It uses SQLite, has no user login, and keeps data local. Several fictional patient profiles can exist side by side.
- MediSaathi is a decision-support and clarity tool. It never prescribes, changes, stops, substitutes, or combines medicines. Every potentially unsafe situation is shown as a warning that needs doctor or pharmacist verification.
- Safety knowledge comes only from a curated, clearly labelled Demonstration_Dataset. Every rule carries a source reference and a review status. MediSaathi does not invent drug interactions, dose limits, or medical facts.
- The LLM provider, model, and API key are configured through environment variables. This document does not fix a provider.
- The LLM is used only to structure OCR text, to read product details from retrieved web page text, and to translate free-text instructions. The LLM never decides which safety findings exist or how severe they are.
- Prescriptions often list only a medicine name, manufacturer, and timing, because strength and composition are printed on the pack. MediSaathi can suggest the missing product details (strength, active ingredients, dosage form) from the Medicine_Knowledge_Base, from a photo of the pack, or from an optional online lookup restricted to trusted sources. Every suggestion shows its source and needs User confirmation. MediSaathi never fills in the dose per intake, frequency, Meal_Relation, or duration from any source other than the prescription or the User.
- Web-sourced values supply product details only. They never create or change safety rules, which come only from the Medicine_Knowledge_Base.
- Reminders work while MediSaathi is open in a browser. SMS, push notifications, and background delivery while the browser is closed are out of scope.
- Out of scope for the MVP: user authentication, multi-user accounts, pharmacy ordering, live drug-database synchronisation, voice input, and printing.

## Glossary

- **MediSaathi**: The complete web application, made up of the Frontend_App and the Backend_API.
- **Frontend_App**: The React single-page application (Vite, Tailwind CSS) used by the User.
- **Backend_API**: The FastAPI service that exposes REST endpoints and persists data in SQLite through SQLAlchemy.
- **Profile_Service**: The Backend_API module that creates, validates, updates, and deletes Patient_Profiles.
- **Upload_Service**: The Backend_API module that validates, stores, and tracks uploaded Prescription files.
- **OCR_Engine**: The Backend_API module that extracts OCR_Text from images and PDFs using Tesseract or an equivalent OCR library.
- **LLM_Gateway**: The Backend_API module that gives every other module one provider-neutral way to call an LLM, and that loads the provider adapter selected by configuration (for example OpenAI, Groq, Google Gemini, or any OpenAI-compatible server).
- **Extraction_Service**: The Backend_API module that sends OCR_Text to the configured LLM through the LLM_Gateway and validates the structured Prescription_Items it returns.
- **Medicine_Knowledge_Base**: The structured database of medicines, ingredients, and rules loaded from the Demonstration_Dataset.
- **Medicine_Resolver**: The Backend_API module that maps a Confirmed_Medicine to a Medicine_Knowledge_Base record and its Active_Ingredients.
- **Medicine_Lookup_Service**: The Backend_API module that finds candidate Product_Details for a Prescription_Item in the Medicine_Knowledge_Base and, where configured, through a web search provider.
- **Safety_Engine**: The deterministic, rule-based Python module that produces Safety_Findings. It does not call an LLM.
- **Vernacular_Assistant**: The Backend_API module that renders medication instructions and safety text in a Supported_Language.
- **Scheduler**: The Backend_API module that proposes a Daily_Schedule and detects Schedule_Conflicts.
- **Reminder_Service**: The Backend_API module that creates Dose_Events and records Dose_Status changes.
- **Dashboard**: The Frontend_App page that summarises medicines, issues, today's schedule, and upcoming reminders.
- **Patient**: The person who takes the medicines.
- **Caregiver**: A person who uses MediSaathi on behalf of a Patient.
- **User**: A Patient or a Caregiver.
- **Patient_Profile**: The stored record of a Patient: name, age, preferred language, optional weight, known allergies, existing medical conditions, wake-up time, sleep time, breakfast time, lunch time, and dinner time.
- **Waking_Period**: The span from the wake-up time to the sleep time of a Patient_Profile. It can cross midnight.
- **Prescription**: One uploaded file, or one manually entered set of medicines, from one prescribing doctor.
- **OCR_Text**: Text extracted from a Prescription file by the OCR_Engine.
- **Prescription_Item**: One medicine line extracted from OCR_Text or entered manually. It is not yet verified by the User.
- **Product_Detail**: A fact that describes the medicine product: manufacturer, strength, Active_Ingredients with strengths, and dosage form. It is usually printed on the pack.
- **Regimen_Detail**: A fact that the doctor prescribed for the Patient: units per dose, frequency, Meal_Relation, duration, and special instructions.
- **Pack_Scan**: A photo of the strip, box, or bottle of a medicine, uploaded to read Product_Details.
- **Enrichment_Suggestion**: A candidate set of Product_Details from the Medicine_Knowledge_Base or a web lookup, with its source, retrieval date, and match score. It is not applied until the User confirms it.
- **Field_Provenance**: The origin label of a field value: Prescription, Pack_Scan, Knowledge_Base, Web_Lookup, or User_Entered.
- **Trusted_Source_List**: The configured list of web domains that the Medicine_Lookup_Service may read.
- **Unmapped Active_Ingredient**: An Active_Ingredient name that matches no canonical ingredient or synonym in the Medicine_Knowledge_Base.
- **Uncertain_Field**: A Prescription_Item field that is empty because the source was unreadable, ambiguous, low-confidence, or not found in the OCR_Text.
- **Confirmed_Medicine**: A Prescription_Item that the User has reviewed and accepted. It has an active or inactive state.
- **Brand_Name**: The proprietary name under which a medicine is sold.
- **Active_Ingredient**: A pharmaceutical substance in a medicine, with a strength per unit.
- **Combination_Medicine**: A medicine that contains more than one Active_Ingredient.
- **Demonstration_Dataset**: The curated, versioned data files that seed the Medicine_Knowledge_Base. Each record and rule carries a source reference and a review status, and is labelled as demonstration data.
- **Dataset_Label**: The text that shows the dataset name, the dataset version, and its demonstration status.
- **Safety_Finding**: A warning produced by the Safety_Engine. Types are duplicate ingredient, interaction, dose limit, missing information, ambiguous information, prescription conflict, monitoring, allergy, condition caution, unidentified medicine, product mismatch, unmapped ingredient, and check not performed.
- **Severity_Level**: One of Information, Caution, or High_Priority.
- **Verification_Required**: A visual indicator for a situation that cannot be resolved automatically. Examples are missing data, ambiguous data, and unreconcilable instructions.
- **Verification_Notice**: Text telling the User to verify with a doctor or pharmacist before changing anything.
- **Cumulative_Daily_Exposure**: The total amount of one Active_Ingredient per day across all active Confirmed_Medicines. It is the sum of (ingredient strength × units per dose × doses per day) with unit normalisation.
- **Therapeutic_Window_Medicine**: A medicine whose Active_Ingredient is flagged in the Medicine_Knowledge_Base as needing careful dose monitoring.
- **Meal_Relation**: One of Before_Food, After_Food, With_Food, Empty_Stomach, At_Bedtime, No_Food_Restriction, or Unspecified.
- **Schedule_Slot**: One of Early morning, Before breakfast, After breakfast, Afternoon, Before dinner, After dinner, or Bedtime.
- **Dose_Entry**: One planned intake of a Confirmed_Medicine at a clock time and Schedule_Slot, with a recorded basis for that time.
- **Daily_Schedule**: The set of Dose_Entries for a Patient_Profile. Its status is Proposed, Accepted, or Outdated.
- **Schedule_Conflict**: A situation in which two or more medication timing requirements cannot be reconciled within the Patient_Profile routine.
- **Dose_Event**: A Dose_Entry for one calendar date, with a Dose_Status.
- **Dose_Status**: One of Pending, Taken, Skipped, or Missed.
- **Grace_Window**: The period after a scheduled time, 60 minutes by default, after which an unmarked Pending Dose_Event becomes Missed.
- **Supported_Language**: English, Hindi, or Marwari.
- **Open_Issue**: A Safety_Finding or Schedule_Conflict that the User has not marked as reviewed with a doctor or pharmacist, plus any Prescription_Item still awaiting review.
- **Medical_Disclaimer**: The standard text stating that MediSaathi supports understanding and does not replace professional medical advice, diagnosis, or prescription.

## Requirements

### Requirement 1: Patient Profile Management

**User Story:** As a Patient or Caregiver, I want to create and maintain a profile with health details and daily routine times, so that safety checks and the schedule fit the Patient.

#### Acceptance Criteria

1. WHEN a User submits a new profile with valid values, THE Profile_Service SHALL create the Patient_Profile and return its identifier.
2. THE Profile_Service SHALL store for each Patient_Profile the name, age, preferred language, optional weight, known allergies, existing medical conditions, wake-up time, sleep time, breakfast time, lunch time, and dinner time.
3. IF the name, age, preferred language, wake-up time, sleep time, or any meal time is missing, THEN THE Profile_Service SHALL reject the submission and name each missing field in a plain-language message.
4. IF the age is not a whole number from 0 to 120, THEN THE Profile_Service SHALL reject the submission and state the accepted range.
5. IF the breakfast, lunch, and dinner times are not in chronological order inside the Waking_Period, THEN THE Profile_Service SHALL reject the submission and explain the expected order.
6. WHEN a User opens the profile form for a new Patient_Profile, THE Frontend_App SHALL pre-fill editable suggested times for wake-up, breakfast, lunch, dinner, and sleep.
7. WHEN a User edits a Patient_Profile, THE Profile_Service SHALL save the changes and apply the validation rules from criteria 3 to 5.
8. WHEN a Patient_Profile field used by the Safety_Engine or the Scheduler changes, THE Backend_API SHALL recompute the Safety_Findings and set the status of an Accepted Daily_Schedule to Outdated.

### Requirement 2: Multiple Prescription Upload

**User Story:** As a Patient or Caregiver, I want to upload several prescriptions from different doctors, so that all my medicines are considered together.

#### Acceptance Criteria

1. THE Upload_Service SHALL accept JPG, JPEG, PNG, and PDF files.
2. WHEN a User submits several files in one action, THE Upload_Service SHALL create a separate Prescription for each file, with a maximum of 10 files per action.
3. IF a submitted file has a content signature that is not JPG, PNG, or PDF, THEN THE Upload_Service SHALL reject that file with a message listing the supported formats and SHALL continue processing the other files.
4. IF a submitted file is larger than 10 MB, THEN THE Upload_Service SHALL reject that file with a message stating the size limit and SHALL continue processing the other files.
5. IF a submitted PDF has more than 10 pages, THEN THE Upload_Service SHALL reject that file with a message stating the page limit.
6. IF a submitted file is corrupted or cannot be opened, THEN THE Upload_Service SHALL mark the Prescription as failed and offer retry, replacement, or manual entry.
7. WHEN a Prescription changes processing state, THE Frontend_App SHALL show its state as uploaded, reading text, extracting medicines, needs review, or failed.
8. WHEN a User chooses manual entry, THE Frontend_App SHALL let the User create a Prescription without a file by entering Prescription_Items directly.

### Requirement 3: OCR Text Extraction

**User Story:** As a Patient or Caregiver, I want the text of my prescription read automatically, so that I do not have to type everything.

#### Acceptance Criteria

1. WHEN a Prescription file is accepted, THE OCR_Engine SHALL extract OCR_Text for every page and store it with the Prescription.
2. WHEN a PDF page contains an embedded text layer, THE OCR_Engine SHALL use that text instead of running image recognition on the page.
3. WHEN a PDF page has no embedded text layer, THE OCR_Engine SHALL render the page to an image and run text recognition on it.
4. WHERE the OCR library reports a confidence value, THE OCR_Engine SHALL store the confidence value with the OCR_Text of each page.
5. IF the OCR_Engine returns fewer than 10 non-whitespace characters for a Prescription, THEN THE Backend_API SHALL mark the Prescription as needing manual entry and SHALL NOT call the Extraction_Service.
6. IF the OCR library is not installed or fails to run, THEN THE Backend_API SHALL report that text reading is unavailable and offer manual entry.
7. WHEN a User opens the review screen for a Prescription, THE Frontend_App SHALL show the original file and the OCR_Text next to the extracted values.

### Requirement 4: AI Structured Extraction

**User Story:** As a Patient or Caregiver, I want the medicine details structured automatically and honestly, so that I only need to check them and not rewrite them.

#### Acceptance Criteria

1. WHEN OCR_Text is available for a Prescription, THE Extraction_Service SHALL request a structured list of Prescription_Items from the configured LLM.
2. THE Extraction_Service SHALL extract for each Prescription_Item the medicine name, Brand_Name, manufacturer, active ingredient as written on the prescription, strength, dosage, frequency, Meal_Relation, duration, special instructions, and prescribing doctor.
3. THE Extraction_Service SHALL validate every LLM response against a defined schema before storing any Prescription_Item.
4. IF an LLM response does not match the schema, THEN THE Extraction_Service SHALL retry once and, if the retry also fails, mark the extraction as failed and offer manual entry.
5. IF a field value is not present in the OCR_Text, THEN THE Extraction_Service SHALL leave the field empty and mark it as an Uncertain_Field.
6. WHEN an extracted medicine name, strength, or dosage cannot be located in the OCR_Text by approximate text matching, THE Extraction_Service SHALL mark that field as an Uncertain_Field.
7. WHEN the OCR_Text of a field is illegible or ambiguous, or the LLM reports low confidence for it, THE Extraction_Service SHALL mark that field as an Uncertain_Field.
8. THE Extraction_Service SHALL store with each extracted field the OCR_Text snippet from which it was taken.
9. THE Extraction_Service SHALL NOT fill an active ingredient from LLM knowledge when the OCR_Text does not state one.
10. IF the LLM API key is not configured or the LLM provider cannot be reached, THEN THE Backend_API SHALL report that AI extraction is unavailable, keep the OCR_Text, and offer manual entry without producing any extracted values.

### Requirement 5: Extracted Medicines Review and Correction

**User Story:** As a Patient or Caregiver, I want to check and correct extracted medicines before they are used, so that a misread prescription never drives safety checks or reminders.

#### Acceptance Criteria

1. WHEN extraction completes, THE Frontend_App SHALL show every Prescription_Item in an editable form next to the original file.
2. THE Frontend_App SHALL mark each Uncertain_Field with an icon and a text label, not by colour alone.
3. WHEN a User edits a field, THE Backend_API SHALL store the edited value, mark the field as user-verified, and retain the originally extracted value.
4. THE Frontend_App SHALL let the User add, edit, and delete Prescription_Items.
5. IF a Prescription_Item has an Uncertain_Field that the User has neither edited nor explicitly confirmed, THEN THE Frontend_App SHALL prevent acceptance of that item and name the fields that need attention.
6. IF the medicine name of a Prescription_Item is empty, THEN THE Frontend_App SHALL prevent acceptance of that item.
7. WHEN a User accepts a Prescription_Item, THE Backend_API SHALL create a Confirmed_Medicine and start ingredient resolution.
8. WHEN a User marks a Confirmed_Medicine as inactive because the course ended or the doctor stopped it, THE Safety_Engine and THE Scheduler SHALL exclude that medicine from new calculations.
9. WHILE a Prescription_Item awaits review, THE Dashboard SHALL count it as an Open_Issue.

### Requirement 6: Medicine Knowledge Base

**User Story:** As a developer and as a User, I want a structured, labelled medicine database, so that ingredient identification and safety rules rest on traceable data.

#### Acceptance Criteria

1. THE Medicine_Knowledge_Base SHALL store for each medicine the Brand_Name, manufacturer, generic name, Active_Ingredients with a strength for each, dosage form, and therapeutic class.
2. THE Medicine_Knowledge_Base SHALL represent a Combination_Medicine as one record linked to several Active_Ingredients, each with its own strength.
3. THE Medicine_Knowledge_Base SHALL store interaction rules, dose-limit rules, monitoring rules, condition-caution rules, and timing-separation rules, each with a source reference and a review status.
4. THE Medicine_Knowledge_Base SHALL store for each dose-limit rule the applicable age band and unit.
5. THE Medicine_Knowledge_Base SHALL store an optional, sourced indication text for a medicine.
6. THE Medicine_Knowledge_Base SHALL store for each canonical Active_Ingredient a list of synonyms, such as alternative international names.
7. THE Medicine_Knowledge_Base SHALL load all seed records from versioned data files that are separate from application code.
8. WHEN the Backend_API starts and the Medicine_Knowledge_Base is empty, THE Backend_API SHALL seed it from the Demonstration_Dataset.
9. IF a seed record fails schema validation, THEN THE Backend_API SHALL skip that record and report it in the startup log without stopping the load of other records.
10. THE Medicine_Knowledge_Base SHALL label every record from the Demonstration_Dataset as demonstration data and expose the Dataset_Label through the Backend_API.

### Requirement 7: Ingredient Resolution

**User Story:** As a Patient or Caregiver, I want brand names mapped to their active ingredients, so that hidden duplicates become visible.

#### Acceptance Criteria

1. WHEN a Confirmed_Medicine is created or edited, THE Medicine_Resolver SHALL compare its medicine name and Brand_Name with Medicine_Knowledge_Base brand names and generic names after normalising case, spacing, and punctuation.
2. WHEN exactly one Medicine_Knowledge_Base record matches the normalised name exactly, THE Medicine_Resolver SHALL link the Confirmed_Medicine to that record and store the match type as exact.
3. WHEN only approximate matches exist, THE Medicine_Resolver SHALL present the candidates to the User and SHALL NOT link a candidate until the User selects it.
4. IF no Medicine_Knowledge_Base record matches and the Confirmed_Medicine has no Active_Ingredients from any source, THEN THE Medicine_Resolver SHALL mark the Confirmed_Medicine as unidentified and THE Safety_Engine SHALL raise a Verification_Required Safety_Finding stating that ingredient-based checks are incomplete for it.
5. IF the active ingredient written on the prescription is not among the Active_Ingredients of the linked record, THEN THE Safety_Engine SHALL raise a product-mismatch Safety_Finding marked Verification_Required.
6. WHEN the linked record is a Combination_Medicine, THE Medicine_Resolver SHALL expose every Active_Ingredient with its strength.
7. WHEN two Confirmed_Medicines with different Brand_Names are linked to records that share an Active_Ingredient, THE Medicine_Resolver SHALL report that shared Active_Ingredient to the Safety_Engine.
8. THE Medicine_Resolver SHALL map every Active_Ingredient name, whatever its source, to a canonical Active_Ingredient using the synonym list of the Medicine_Knowledge_Base.
9. IF an Active_Ingredient name matches no canonical ingredient or synonym, THEN THE Medicine_Resolver SHALL keep the name as written and mark it as an Unmapped Active_Ingredient.

### Requirement 8: Product Detail Enrichment from Knowledge Base and Web Lookup

**User Story:** As a Patient or Caregiver whose prescription lists only a medicine name, company, and timing, I want MediSaathi to suggest the missing product details from a traceable source, so that I do not have to copy them from the pack, and I stay in control of what is accepted.

#### Acceptance Criteria

1. WHEN a Prescription_Item has a medicine name and lacks strength, Active_Ingredients, or dosage form, THE Frontend_App SHALL offer the User a "find details" action for that item.
2. WHEN the User starts "find details", THE Medicine_Lookup_Service SHALL search the Medicine_Knowledge_Base using the medicine name, the manufacturer, and the dosage form when stated, and SHALL return the matching records as Enrichment_Suggestions.
3. WHERE web lookup is configured, WHEN the User requests an online lookup for a Prescription_Item, THE Medicine_Lookup_Service SHALL query the web search provider for web-based Enrichment_Suggestions.
4. WHEN the User requests an online lookup for the first time, THE Frontend_App SHALL show a notice that the medicine name, manufacturer, and dosage form are sent to an external search provider and SHALL require the User to acknowledge it before the request is sent.
5. THE Medicine_Lookup_Service SHALL send only the medicine name, manufacturer, and dosage form to the web search provider.
6. THE Medicine_Lookup_Service SHALL use only pages from domains in the Trusted_Source_List.
7. THE Medicine_Lookup_Service SHALL take every Product_Detail value of a web-based Enrichment_Suggestion from text retrieved from a trusted page and SHALL store its source URL, supporting text snippet, and retrieval date.
8. IF a Product_Detail value is not present in the retrieved text, THEN THE Medicine_Lookup_Service SHALL leave it empty and SHALL NOT fill it from LLM knowledge.
9. THE Medicine_Lookup_Service SHALL NOT fill, change, or suggest any Regimen_Detail.
10. THE Medicine_Lookup_Service SHALL NOT add or change any record or rule in the Medicine_Knowledge_Base.
11. WHEN one or more Enrichment_Suggestions exist, THE Frontend_App SHALL list them with their source and match score and SHALL require the User to select and confirm one, with none preselected.
12. WHEN the User confirms an Enrichment_Suggestion, THE Backend_API SHALL write its Product_Details into the Prescription_Item as editable values with their Field_Provenance.
13. WHEN a Product_Detail is applied to a Prescription_Item, THE Frontend_App SHALL keep the item in the review state until the User accepts it.
14. THE Frontend_App SHALL show the Field_Provenance of every Product_Detail field, with the source link and retrieval date for web results and a note to compare the value with the medicine pack.
15. IF no Enrichment_Suggestion is found, THEN THE Frontend_App SHALL state that no match was found and offer Pack_Scan and manual entry.
16. IF the web search provider is not configured, cannot be reached, or does not answer within 30 seconds, THEN THE Frontend_App SHALL state that online lookup is unavailable and offer Pack_Scan and manual entry.
17. IF a confirmed strength or Active_Ingredient from the Medicine_Knowledge_Base, a web lookup, or a Pack_Scan differs from the value written on the prescription, THEN THE Safety_Engine SHALL raise a Verification_Required product-mismatch Safety_Finding that shows both values.
18. IF an Active_Ingredient of an active Confirmed_Medicine is unmapped, THEN THE Safety_Engine SHALL raise a Verification_Required Safety_Finding stating that interaction and dose-limit checks are incomplete for that ingredient.

### Requirement 9: Medicine Pack Scan

**User Story:** As a Patient or Caregiver, I want to photograph the strip, box, or bottle of a medicine, so that strength and ingredients are read from the pack itself.

#### Acceptance Criteria

1. THE Upload_Service SHALL accept JPG, JPEG, and PNG images as Pack_Scans attached to a Prescription_Item, subject to the file signature and 10 MB size rules of Requirement 2.
2. WHEN a Pack_Scan is accepted, THE OCR_Engine SHALL extract OCR_Text from it.
3. WHEN OCR_Text of a Pack_Scan is available, THE Extraction_Service SHALL extract the Brand_Name, manufacturer, Active_Ingredients with strengths, strength, and dosage form.
4. IF a Pack_Scan value is not present in the OCR_Text, THEN THE Extraction_Service SHALL leave the field empty and mark it as an Uncertain_Field.
5. THE Extraction_Service SHALL NOT extract any Regimen_Detail from a Pack_Scan.
6. WHEN Pack_Scan extraction completes, THE Frontend_App SHALL show the extracted Product_Details beside the pack image and the current Prescription_Item values, and SHALL require the User to confirm each value before it is applied.
7. IF the medicine name read from a Pack_Scan does not approximately match the medicine name of the Prescription_Item, THEN THE Frontend_App SHALL warn that the pack may be a different medicine and SHALL require explicit confirmation before applying any value.
8. WHEN the User confirms a Pack_Scan value, THE Backend_API SHALL write it into the Prescription_Item with the Field_Provenance Pack_Scan.
9. IF the OCR_Engine cannot read text from a Pack_Scan, THEN THE Frontend_App SHALL ask the User for a clearer photo and offer manual entry.

### Requirement 10: Duplicate Ingredient Detection

**User Story:** As a Patient or Caregiver, I want to know when different brand names contain the same ingredient, so that I do not take too much of it unknowingly.

#### Acceptance Criteria

1. WHEN two or more active Confirmed_Medicines share an Active_Ingredient, THE Safety_Engine SHALL create a duplicate-ingredient Safety_Finding that lists the ingredient, the medicines, and the Prescriptions and prescribing doctors involved.
2. THE Safety_Engine SHALL detect shared Active_Ingredients across different Prescriptions, across different Brand_Names, and within one Prescription.
3. WHEN strength, units per dose, and doses per day are known for every medicine in a duplicate group, THE Safety_Engine SHALL calculate the Cumulative_Daily_Exposure for the shared Active_Ingredient after normalising units.
4. IF any value needed for the Cumulative_Daily_Exposure is missing or the units cannot be reconciled, THEN THE Safety_Engine SHALL state that the exposure could not be calculated, name the reason, and mark the finding Verification_Required.
5. IF a dose-limit rule applies to the Active_Ingredient and the Cumulative_Daily_Exposure exceeds it, THEN THE Safety_Engine SHALL raise a High_Priority Safety_Finding that states the limit and its source reference.
6. THE Safety_Engine SHALL NOT recommend which medicine to stop or reduce.
7. THE Frontend_App SHALL show a Verification_Notice with every duplicate-ingredient Safety_Finding.
8. WHEN an Active_Ingredient is an Unmapped Active_Ingredient, THE Safety_Engine SHALL compare it with other Active_Ingredients by normalised text for duplicate detection.

### Requirement 11: Drug Interaction Detection

**User Story:** As a Patient or Caregiver, I want to be warned about known interactions between my medicines, so that I can ask my doctor or pharmacist about them.

#### Acceptance Criteria

1. WHEN two active Confirmed_Medicines contain Active_Ingredients that have an interaction rule in the Medicine_Knowledge_Base, THE Safety_Engine SHALL create an interaction Safety_Finding.
2. THE Safety_Engine SHALL take the Severity_Level of an interaction Safety_Finding only from the severity stored in the matching rule.
3. THE Safety_Engine SHALL include in each interaction Safety_Finding the explanation text and source reference from the matching rule.
4. THE Safety_Engine SHALL include in each interaction Safety_Finding a recommendation for professional review.
5. IF a Confirmed_Medicine is unidentified, THEN THE Safety_Engine SHALL state that the interaction check is incomplete for that medicine.
6. WHEN the interaction check produces no interaction Safety_Finding, THE Frontend_App SHALL state that no interactions were found in the dataset named by the Dataset_Label and that this does not prove that none exist.

### Requirement 12: Dosage Safety

**User Story:** As a Patient or Caregiver, I want unclear, missing, or conflicting dosage information to be flagged, so that I do not guess.

#### Acceptance Criteria

1. IF an active Confirmed_Medicine lacks strength, dose quantity, frequency, or duration, THEN THE Safety_Engine SHALL raise a missing-information Safety_Finding marked Verification_Required that lists the missing fields.
2. IF the dosage or frequency of an active Confirmed_Medicine cannot be converted to a definite number of doses per day, THEN THE Safety_Engine SHALL raise an ambiguous-information Safety_Finding marked Verification_Required and SHALL exclude that medicine from Cumulative_Daily_Exposure.
3. WHEN a dose-limit rule applies and the daily dose of one Confirmed_Medicine exceeds the limit, THE Safety_Engine SHALL raise a High_Priority dose-limit Safety_Finding that states the limit, the age band, and the source reference.
4. IF no dose-limit rule matches the age in the Patient_Profile, THEN THE Safety_Engine SHALL state that the dose-limit check was not performed for that ingredient.
5. WHEN the same Medicine_Knowledge_Base record appears in two Prescriptions with different dose or frequency, THE Safety_Engine SHALL raise a prescription-conflict Safety_Finding marked Verification_Required.
6. THE Safety_Engine SHALL return Safety_Findings without modifying any stored Confirmed_Medicine value.

### Requirement 13: Therapeutic Window Alerts

**User Story:** As a Patient or Caregiver, I want high-risk medicines that need careful monitoring to be highlighted, so that I know to follow up with my doctor.

#### Acceptance Criteria

1. WHEN an active Confirmed_Medicine is a Therapeutic_Window_Medicine, THE Safety_Engine SHALL create a monitoring Safety_Finding that shows the monitoring guidance text and source reference from the Medicine_Knowledge_Base.
2. IF the Confirmed_Medicine has no monitoring note recorded by the User or in the prescription special instructions, THEN THE Safety_Engine SHALL mark the monitoring Safety_Finding as Verification_Required with the label "monitoring information not recorded".
3. THE Frontend_App SHALL let the User enter and edit a monitoring note for each Confirmed_Medicine.
4. THE Safety_Engine SHALL NOT estimate drug levels, judge whether monitoring is adequate, or state safe ranges that are absent from the Medicine_Knowledge_Base.

### Requirement 14: Allergy and Condition Checks

**User Story:** As a Patient or Caregiver, I want known allergies and medical conditions compared with my medicines, so that obvious conflicts are flagged.

#### Acceptance Criteria

1. WHEN a known allergy in the Patient_Profile matches, after normalisation, the Brand_Name, an Active_Ingredient, or the therapeutic class of an active Confirmed_Medicine, THE Safety_Engine SHALL raise a High_Priority allergy Safety_Finding.
2. WHEN a condition-caution rule links an Active_Ingredient of an active Confirmed_Medicine to a condition in the Patient_Profile, THE Safety_Engine SHALL raise a Caution condition-caution Safety_Finding with the rule explanation and source reference.
3. IF a known allergy entry does not match any term in the Medicine_Knowledge_Base, THEN THE Frontend_App SHALL list that entry as not automatically checked.

### Requirement 15: Safety Guardrails and Presentation

**User Story:** As a Patient or Caregiver, I want safety results that are traceable, never overstated, and never acted on automatically, so that I can trust what I see.

#### Acceptance Criteria

1. WHEN the Safety_Engine receives identical Confirmed_Medicines, Patient_Profile, and Medicine_Knowledge_Base data, THE Safety_Engine SHALL return identical Safety_Findings.
2. THE Safety_Engine SHALL NOT use LLM output to decide whether a Safety_Finding exists or what its Severity_Level is.
3. THE Safety_Engine SHALL attach to each Safety_Finding its type, Severity_Level, involved medicines, rule source reference, and Dataset_Label.
4. THE Frontend_App SHALL show a Verification_Notice with every Caution and High_Priority Safety_Finding.
5. WHEN the Safety_Engine produces no Safety_Findings, THE Frontend_App SHALL state that the checks found no issues in the named dataset and that this is not a confirmation that the regimen is safe.
6. THE Frontend_App SHALL NOT describe any medicine regimen as safe, approved, or risk-free.
7. THE Backend_API SHALL NOT provide any function that changes, stops, substitutes, combines, or prescribes a medicine on the User's behalf.
8. WHEN a Confirmed_Medicine is created, edited, deactivated, or deleted, THE Backend_API SHALL recompute the Safety_Findings for the Patient_Profile.

### Requirement 16: Open Issue Tracking

**User Story:** As a Caregiver, I want to record which warnings I have discussed with a doctor or pharmacist, so that the dashboard shows what still needs attention.

#### Acceptance Criteria

1. THE Backend_API SHALL give every Safety_Finding and Schedule_Conflict a state of Open or Reviewed.
2. WHEN a User marks an issue as reviewed with a doctor or pharmacist, THE Backend_API SHALL store the state Reviewed, the review date, and an optional note.
3. WHILE an issue is Reviewed, THE Frontend_App SHALL keep the issue visible with its review date and note.
4. WHEN the Safety_Findings are recomputed, THE Backend_API SHALL keep the Reviewed state of an issue only if its type, involved medicines, and the dose and frequency values of those medicines are unchanged.
5. WHEN the inputs of a Reviewed issue have changed, THE Backend_API SHALL set the issue back to Open.
6. THE Frontend_App SHALL list all Open_Issues on the Medicine Safety Analysis page, ordered by Severity_Level with High_Priority first.

### Requirement 17: Vernacular Medication Assistant

**User Story:** As a Patient who is more comfortable in Hindi or Marwari, I want my medicine instructions in simple language, so that I understand how to take each medicine.

#### Acceptance Criteria

1. THE Vernacular_Assistant SHALL render medication instructions in English, Hindi, and, where curated text exists, Marwari.
2. THE Vernacular_Assistant SHALL render Meal_Relation, timing, frequency labels, missed-dose guidance, and general warnings from curated phrase templates.
3. WHEN the Meal_Relation is Before_Food, After_Food, With_Food, or At_Bedtime and the language is Hindi, THE Vernacular_Assistant SHALL render "खाना खाने से पहले", "खाना खाने के बाद", "खाने के साथ", or "सोने से पहले" respectively.
4. THE Vernacular_Assistant SHALL insert the prescribed dose, strength, and numbers into rendered text exactly as stored, without translating, rounding, or reformatting them.
5. WHERE the selected language is Marwari and a phrase has no curated Marwari text, THE Vernacular_Assistant SHALL show the Hindi phrase with a notice that Marwari is not available for that phrase.
6. WHEN a Confirmed_Medicine has free-text special instructions, THE Vernacular_Assistant SHALL translate them with the LLM, label the result as machine-translated, and show the original text beside it.
7. IF a machine translation does not contain every number found in the original text, THEN THE Vernacular_Assistant SHALL show the original text with a notice that translation was not possible.
8. IF the LLM is unavailable when a translation is requested, THEN THE Vernacular_Assistant SHALL show the original text with a notice.
9. WHEN the Medicine_Knowledge_Base has a sourced indication for the linked medicine, THE Vernacular_Assistant SHALL show what the medicine is used for in the selected language.
10. IF the Medicine_Knowledge_Base has no sourced indication for the linked medicine, THEN THE Vernacular_Assistant SHALL show that the purpose is not available and tell the User to ask a doctor or pharmacist.
11. THE Vernacular_Assistant SHALL show for each medicine when to take it, the food instruction, the warnings from the Medicine_Knowledge_Base, and what to do when instructions are unclear.
12. WHEN the Frontend_App shows a Safety_Finding in Hindi, THE Vernacular_Assistant SHALL use a curated Hindi title and Verification_Notice, and SHALL show the rule explanation in English with a notice when no curated Hindi explanation exists.
13. THE Vernacular_Assistant SHALL NOT output medical advice that does not come from prescription data, the Medicine_Knowledge_Base, or curated phrase templates.

### Requirement 18: Interface Localisation and Language Settings

**User Story:** As a User, I want the whole interface in English or Hindi and an easy way to switch, so that I can use the application comfortably.

#### Acceptance Criteria

1. THE Frontend_App SHALL provide navigation, headings, buttons, form labels, warnings, and error messages in English and Hindi.
2. THE Frontend_App SHALL show a language switcher in the header of every page.
3. WHEN a User selects a language, THE Frontend_App SHALL change the interface language without reloading the page and SHALL store the choice.
4. IF a Hindi text is missing for an interface element, THEN THE Frontend_App SHALL show the English text and SHALL NOT show the internal text key.
5. THE Frontend_App SHALL provide a Language Settings page where the User chooses the interface language and the instruction language separately.
6. WHEN the User changes the instruction language, THE Frontend_App SHALL re-render medicine instructions and the Daily_Schedule in that Supported_Language without a new upload.

### Requirement 19: Daily Schedule Generation

**User Story:** As a Patient or Caregiver, I want one proposed daily routine for all my medicines, so that I know what to take and when.

#### Acceptance Criteria

1. WHEN a User requests a schedule, THE Scheduler SHALL create a Proposed Daily_Schedule from the frequency, intervals, Meal_Relation, wake-up time, sleep time, and meal times of every active Confirmed_Medicine that has a definite frequency.
2. THE Scheduler SHALL assign each Dose_Entry to exactly one Schedule_Slot and one clock time inside the Waking_Period.
3. WHEN a Prescription_Item states explicit clock times, THE Scheduler SHALL use exactly those times.
4. WHEN a Prescription_Item states a Meal_Relation of Before_Food, After_Food, With_Food, or Empty_Stomach, THE Scheduler SHALL place the dose relative to the Patient_Profile meal time using the documented offsets.
5. WHEN a Prescription_Item states only a number of doses per day without times, THE Scheduler SHALL place the doses according to the documented frequency mapping and SHALL label each resulting time as assumed.
6. WHEN a Prescription_Item states an interval in hours, THE Scheduler SHALL place doses at that interval and SHALL NOT move any dose to fit the Waking_Period.
7. WHEN a Prescription_Item is as-needed, THE Scheduler SHALL list it separately as "only when needed" and SHALL NOT create Dose_Entries or reminders for it.
8. IF an active Confirmed_Medicine has no definite frequency, THEN THE Scheduler SHALL list it as not scheduled with the reason and a Verification_Required indicator.
9. THE Scheduler SHALL record for each Dose_Entry the basis of its time: explicit time, meal rule, interval, or assumed mapping.
10. WHEN a User accepts a Proposed Daily_Schedule, THE Backend_API SHALL set its status to Accepted and THE Reminder_Service SHALL create the Dose_Events.
11. WHEN the inputs of an Accepted Daily_Schedule change, THE Frontend_App SHALL show that the schedule needs review and SHALL keep the existing Accepted Daily_Schedule in effect until the User accepts a new one.

### Requirement 20: Schedule Conflict Detection

**User Story:** As a Patient or Caregiver, I want timing problems shown to me instead of being silently fixed, so that a doctor or pharmacist can decide.

#### Acceptance Criteria

1. IF an explicit clock time or interval-derived time falls outside the Waking_Period, THEN THE Scheduler SHALL raise a Schedule_Conflict that names the medicine and the requirement.
2. IF a Before_Food or Empty_Stomach requirement would place a dose outside the Waking_Period, THEN THE Scheduler SHALL raise a Schedule_Conflict that names the medicine and the requirement.
3. IF two Dose_Entries with incompatible Meal_Relations fall within the same meal window, THEN THE Scheduler SHALL raise a Schedule_Conflict that names both medicines.
4. IF a timing-separation rule in the Medicine_Knowledge_Base requires a minimum gap between two Active_Ingredients and the Dose_Entries are closer than that gap, THEN THE Scheduler SHALL raise a Schedule_Conflict that states the rule and its source reference.
5. IF the doses required by a medicine cannot fit inside the Waking_Period at the stated interval, THEN THE Scheduler SHALL raise a Schedule_Conflict.
6. WHEN a Schedule_Conflict is raised, THE Frontend_App SHALL show it with the Verification_Required indicator, a plain-language explanation in the selected language, and a Verification_Notice.
7. THE Scheduler SHALL NOT change any dose time or Meal_Relation to resolve a Schedule_Conflict.

### Requirement 21: Timeline Display

**User Story:** As an older Patient, I want my day shown as a simple timeline, so that I can see at a glance what to take next.

#### Acceptance Criteria

1. THE Frontend_App SHALL show the Daily_Schedule as a timeline in this order: Early morning, Before breakfast, After breakfast, Afternoon, Before dinner, After dinner, Bedtime.
2. THE Frontend_App SHALL show for each Dose_Entry the medicine name, strength, prescribed dose, clock time, and Meal_Relation label in the selected language.
3. WHEN a Schedule_Slot has no Dose_Entries, THE Frontend_App SHALL omit that slot from the timeline.
4. WHEN a lunch-related Dose_Entry exists, THE Frontend_App SHALL show it in the Afternoon slot with its lunch Meal_Relation label.
5. WHEN a User selects a Dose_Entry, THE Frontend_App SHALL show the basis of its time and the medicine instructions.
6. WHILE the Daily_Schedule is Proposed, THE Frontend_App SHALL show a banner stating that the schedule is a proposal to review and that it is not yet verified.
7. WHILE Open_Issues exist, THE Frontend_App SHALL show the Schedule_Conflicts and High_Priority Safety_Findings above the timeline.

### Requirement 22: Reminders and Dose Tracking

**User Story:** As an older Patient or a Caregiver, I want reminders and a simple way to record what was taken, so that doses are not forgotten or repeated.

#### Acceptance Criteria

1. WHEN a Daily_Schedule is accepted, THE Reminder_Service SHALL create a Pending Dose_Event for each scheduled dose on each day that the medicine is active.
2. WHEN the scheduled time of a Pending Dose_Event is reached while the Frontend_App is open, THE Frontend_App SHALL show an in-app reminder with the medicine, dose, and Meal_Relation label in the selected language.
3. WHERE the browser notification permission is granted, THE Frontend_App SHALL also show a browser notification for the reminder.
4. WHEN a User marks a Dose_Event as taken, THE Reminder_Service SHALL set its Dose_Status to Taken and store the action time.
5. WHEN a User marks a Dose_Event as skipped, THE Reminder_Service SHALL set its Dose_Status to Skipped and store the action time.
6. IF a Pending Dose_Event is still unmarked after its Grace_Window, THEN THE Reminder_Service SHALL set its Dose_Status to Missed.
7. WHEN a Dose_Event becomes Missed, THE Frontend_App SHALL tell the User not to take a double dose to make up for it and to ask a doctor or pharmacist if unsure, in the selected language.
8. THE Frontend_App SHALL NOT recommend doubling a dose or taking two doses together after a Missed or Skipped Dose_Event.
9. WHEN a User changes the Dose_Status of a Dose_Event, THE Reminder_Service SHALL record the previous status, the new status, and the time of the change.
10. WHEN the Frontend_App opens and Pending Dose_Events are past their Grace_Window, THE Reminder_Service SHALL set those Dose_Events to Missed.
11. THE Frontend_App SHALL state in the reminder settings that reminders work only while MediSaathi is open in the browser.

### Requirement 23: Medicine History

**User Story:** As a Caregiver, I want a history of every dose outcome, so that I can show my doctor what was actually taken.

#### Acceptance Criteria

1. THE Backend_API SHALL store for each Dose_Event the date, scheduled time, medicine, Dose_Status, and action time.
2. WHEN a User opens the Medicine History page, THE Frontend_App SHALL list Dose_Events grouped by day with the newest day first.
3. THE Frontend_App SHALL let the User filter the history by date range, medicine, and Dose_Status.
4. THE Frontend_App SHALL show for each day the number of Taken, Skipped, Missed, and Pending Dose_Events.
5. WHEN a Confirmed_Medicine is marked inactive, THE Backend_API SHALL retain its Dose_Events in the history.

### Requirement 24: Dashboard

**User Story:** As a Patient or Caregiver, I want one overview page of my medication situation, so that I know what needs attention today.

#### Acceptance Criteria

1. THE Dashboard SHALL show the number of active Confirmed_Medicines and the number of uploaded Prescriptions.
2. THE Dashboard SHALL show the number of duplicate-ingredient Safety_Findings and the number of interaction Safety_Findings, split by Severity_Level.
3. THE Dashboard SHALL show the number of Open_Issues.
4. THE Dashboard SHALL show today's Dose_Events with their Dose_Status.
5. THE Dashboard SHALL show the next three upcoming Pending Dose_Events.
6. THE Dashboard SHALL show a chart of Taken, Skipped, and Missed Dose_Events for the last 7 days.
7. THE Dashboard SHALL mark Information, Caution, High_Priority, and Verification_Required items with four distinct indicators, each with an icon and a text label.
8. WHILE no Confirmed_Medicines exist or the Safety_Findings are not yet computed, THE Dashboard SHALL show "not yet checked" in place of issue counts of zero.
9. IF no Patient_Profile exists, THEN THE Dashboard SHALL direct the User to create one.
10. THE Dashboard SHALL show the Medical_Disclaimer.

### Requirement 25: Accessible, Elderly-Friendly Interface and Navigation

**User Story:** As an older Patient, I want large, clear, simple screens that work on my phone, so that I can use the application without help.

#### Acceptance Criteria

1. THE Frontend_App SHALL provide these pages: Landing, Patient Profile, Dashboard, Prescription Upload, Extracted Medicines Review, Medicine Safety Analysis, Daily Schedule, Medicine History, and Language Settings.
2. THE Frontend_App SHALL provide primary navigation to every page except the Landing page from every page, with a text label on every item.
3. THE Frontend_App SHALL use a base text size of at least 18 px.
4. THE Frontend_App SHALL use text and background colours with a contrast ratio of at least 4.5:1.
5. THE Frontend_App SHALL make every button, link, and form control at least 44 by 44 CSS pixels.
6. THE Frontend_App SHALL NOT use colour as the only means of conveying a Severity_Level or status.
7. THE Frontend_App SHALL fit viewport widths from 360 px to 1440 px without horizontal scrolling.
8. THE Frontend_App SHALL let a User operate every control by keyboard and SHALL show a visible focus indicator.
9. WHEN an operation fails, THE Frontend_App SHALL show a plain-language message that names the next step, without technical identifiers or stack traces.
10. IF a page needs a Patient_Profile and none is selected, THEN THE Frontend_App SHALL redirect the User to the Patient Profile page.

### Requirement 26: Error Handling and Resilience

**User Story:** As a User, I want clear feedback when something fails, so that I know what to do next and do not lose my work.

#### Acceptance Criteria

1. IF a request to the Backend_API fails validation, THEN THE Backend_API SHALL return an HTTP 4xx response with an error code and a human-readable message and SHALL NOT include internal details.
2. IF an unexpected error occurs in the Backend_API, THEN THE Backend_API SHALL return an HTTP 500 response with a generic message and an error identifier, and SHALL log the details without patient data.
3. IF the Backend_API is unreachable, THEN THE Frontend_App SHALL show a message that the service is not reachable and offer a retry action.
4. WHILE OCR or LLM processing is running, THE Frontend_App SHALL show a progress indicator and SHALL disable duplicate submission of the same Prescription.
5. IF OCR or LLM processing exceeds 60 seconds, THEN THE Backend_API SHALL stop the operation, mark the Prescription as failed, and offer retry or manual entry.
6. WHEN the Backend_API receives a request for a Patient_Profile that does not exist, THE Backend_API SHALL return an HTTP 404 response.

### Requirement 27: Privacy and Security

**User Story:** As a Patient, I want my health information protected, so that it is not exposed.

#### Acceptance Criteria

1. THE MediSaathi SHALL read the LLM provider, model, and API key from environment variables.
2. THE MediSaathi SHALL NOT include secrets in source code, API responses, or logs.
3. THE MediSaathi SHALL provide an example environment file without secret values and SHALL exclude the real environment file from version control.
4. THE Extraction_Service SHALL send only the OCR_Text of a Prescription to the LLM provider and SHALL NOT send the Patient_Profile name or other profile fields.
5. THE Vernacular_Assistant SHALL send only the instruction text to be translated to the LLM provider.
6. THE Extraction_Service SHALL send only the retrieved page text and the medicine name to the LLM provider when it reads Product_Details from a web page, and SHALL NOT send Patient_Profile fields.
7. WHEN a User first uses an AI feature, THE Frontend_App SHALL show a notice that prescription text is sent to an external AI provider and SHALL require the User to acknowledge it.
8. THE Upload_Service SHALL store uploaded files, including Pack_Scans, outside any publicly served directory under randomly generated names that do not contain patient information.
9. THE Backend_API SHALL exclude patient names, OCR_Text, and file contents from application logs.
10. WHEN a User requests deletion of a Patient_Profile, THE Backend_API SHALL delete the profile and all its Prescriptions, Pack_Scans, stored files, Confirmed_Medicines, Safety_Findings, Daily_Schedules, and Dose_Events.
11. THE Backend_API SHALL accept cross-origin requests only from the configured Frontend_App origin.

### Requirement 28: Demonstration Data and Disclaimers

**User Story:** As an evaluator or first-time User, I want realistic fictional data and clear disclaimers, so that I can see the whole workflow safely.

#### Acceptance Criteria

1. WHEN a User selects "Load demo patient", THE Backend_API SHALL create a fictional Patient_Profile marked as demonstration data, with sample Prescriptions and Prescription_Items.
2. THE MediSaathi SHALL include sample prescription images and sample Pack_Scan images that are entirely synthetic and contain no real patient information.
3. THE demonstration data SHALL include at least one duplicate ingredient across two Brand_Names, one interaction, one Therapeutic_Window_Medicine, one Schedule_Conflict, one ambiguous Prescription_Item, and one Prescription_Item that lists only a medicine name, manufacturer, and timing.
4. THE Frontend_App SHALL show the Dataset_Label wherever content from the Demonstration_Dataset is displayed.
5. THE Frontend_App SHALL show the Medical_Disclaimer on the Landing page, the Medicine Safety Analysis page, the Daily Schedule page, and in the page footer.
6. THE Frontend_App SHALL provide the Medical_Disclaimer in English and Hindi.
7. THE Frontend_App SHALL show a Verification_Notice wherever a medication instruction, warning, or schedule is displayed.

### Requirement 29: Modular Architecture and REST API

**User Story:** As a developer, I want separated modules behind a REST API, so that each part can be tested and replaced independently.

#### Acceptance Criteria

1. THE Backend_API SHALL expose its functions as JSON REST endpoints under a versioned path prefix and publish OpenAPI documentation.
2. THE Backend_API SHALL validate every request and response body with Pydantic schemas.
3. THE Backend_API SHALL persist data in SQLite through SQLAlchemy.
4. THE Backend_API SHALL implement the OCR_Engine, LLM_Gateway, Extraction_Service, Medicine_Lookup_Service, Medicine_Knowledge_Base and Medicine_Resolver, Safety_Engine, Vernacular_Assistant, Scheduler, and Reminder_Service as separate packages.
5. THE Safety_Engine package SHALL NOT import from the Extraction_Service package, the Medicine_Lookup_Service package, the LLM_Gateway package, or any web client package.
6. THE Frontend_App SHALL communicate with the Backend_API only through the REST endpoints, using a base URL read from an environment variable.
7. WHEN a client requests the health endpoint, THE Backend_API SHALL report whether OCR is available, whether the LLM is configured, the active LLM provider name and model, the registered LLM provider names, whether web lookup is configured, whether the Medicine_Knowledge_Base is loaded, and the Dataset_Label.
8. THE Backend_API SHALL call the LLM only through the LLM_Gateway, the web search provider only through a search provider interface, and the OCR library only through an OCR engine interface.
9. WHEN the configured LLM provider name changes to another registered provider, THE LLM_Gateway SHALL use the adapter of that provider without any change to the Extraction_Service, the Medicine_Lookup_Service, or the Vernacular_Assistant.
10. IF the configured LLM provider name is not registered, THEN THE Backend_API SHALL log the registered provider names, report AI features as unavailable, and continue to start.
11. WHERE the configured LLM provider does not support strict schema output, THE LLM_Gateway SHALL use the strongest JSON output mode that the provider supports, and THE Extraction_Service SHALL still validate every response against the schema.
12. WHEN an LLM response wraps a JSON object in code fences or surrounding text, THE LLM_Gateway SHALL extract the JSON object before schema validation.

### Requirement 30: Documentation and Setup

**User Story:** As a developer or evaluator, I want setup and data documentation, so that I can run the project and extend the knowledge base correctly.

#### Acceptance Criteria

1. THE MediSaathi SHALL include a README with prerequisites, Tesseract installation steps for Windows, backend setup, frontend setup, environment variables, run commands, test commands, and a demonstration walkthrough.
2. THE README SHALL list the known limitations of the MVP and include the Medical_Disclaimer.
3. THE MediSaathi SHALL include documentation of the Medicine_Knowledge_Base data format, with the rule that every record and rule needs a source reference and a review status.
4. THE MediSaathi SHALL include documentation of the curated phrase templates and the process for adding a Supported_Language phrase.
5. THE MediSaathi SHALL include documentation of the Scheduler frequency mapping and meal offsets.
6. THE MediSaathi SHALL include documentation of how to configure web lookup, including the search provider settings and the Trusted_Source_List, and of what data web lookup sends to the provider.
7. THE MediSaathi SHALL include documentation of how to select an LLM provider through configuration and how to add a new provider adapter to the LLM_Gateway.
