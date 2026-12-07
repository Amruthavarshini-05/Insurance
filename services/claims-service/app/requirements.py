"""Claim types, required documents and what the AI must read from each document.
Must match docs/02-domain-context.md §4c (assumptions pending business confirmation)."""

DOC_SPECS: dict[str, dict] = {
    "DISCHARGE_SUMMARY": {
        "label": "Discharge summary",
        "description": "Issued by the hospital at discharge: patient name, admission and discharge dates, diagnosis.",
        "fields": ["patient_name", "hospital_name", "admission_date", "discharge_date", "diagnosis"],
    },
    "HOSPITAL_BILL": {
        "label": "Final hospital bill",
        "description": "The itemised final bill with the patient name, bill date and total amount.",
        "fields": ["patient_name", "hospital_name", "bill_number", "bill_date", "total_amount"],
    },
    "PAYMENT_RECEIPT": {
        "label": "Payment receipt",
        "description": "Receipt showing you paid the hospital bill.",
        "fields": ["payer_name", "receipt_number", "receipt_date", "amount_paid"],
    },
    "PRESCRIPTION_OR_REPORT": {
        "label": "Prescriptions or test reports",
        "description": "Optional: doctor's prescriptions or lab reports related to the treatment.",
        "fields": ["patient_name", "document_date", "doctor_or_lab"],
    },
    "REPAIR_ESTIMATE": {
        "label": "Repair estimate or invoice",
        "description": "Garage estimate or final repair invoice with the vehicle number and total amount.",
        "fields": ["garage_name", "vehicle_number", "estimate_date", "total_amount"],
    },
    "DRIVING_LICENCE": {
        "label": "Driving licence",
        "description": "Licence of the person driving at the time of the accident.",
        "fields": ["holder_name", "licence_number", "valid_until"],
    },
    "VEHICLE_RC": {
        "label": "Vehicle registration certificate (RC)",
        "description": "Registration certificate of the insured vehicle.",
        "fields": ["owner_name", "vehicle_number", "registration_date"],
    },
    "DAMAGE_PHOTO": {
        "label": "Photos of the damage",
        "description": "Optional: clear photos of the damaged vehicle.",
        "fields": [],
    },
    "FIR": {
        "label": "FIR (police complaint)",
        "description": "First Information Report filed with the police.",
        "fields": ["complainant_name", "fir_number", "fir_date", "police_station"],
    },
    "POLICE_FINAL_REPORT": {
        "label": "Police final report (non-traceable)",
        "description": "Police report stating the vehicle could not be traced.",
        "fields": ["report_number", "report_date", "police_station"],
    },
    "DEATH_CERTIFICATE": {
        "label": "Death certificate",
        "description": "Death certificate issued by the municipal authority.",
        "fields": ["deceased_name", "date_of_death", "registration_number"],
    },
    "NOMINEE_ID_PROOF": {
        "label": "Nominee ID proof",
        "description": "Government photo ID of the nominee (Aadhaar, PAN, passport or voter ID).",
        "fields": ["name", "id_number"],
    },
    "BANK_PROOF": {
        "label": "Nominee bank proof",
        "description": "Cancelled cheque or bank statement of the nominee's account.",
        "fields": ["account_holder_name", "bank_name", "ifsc"],
    },
    "MEDICAL_CAUSE_OF_DEATH": {
        "label": "Medical cause-of-death certificate",
        "description": "Optional: certificate from the doctor stating the cause of death.",
        "fields": ["deceased_name", "cause_of_death", "date_of_death"],
    },
}

CLAIM_TYPES: dict[str, dict] = {
    "HOSPITALISATION": {
        "product_code": "HEALTH",
        "label": "Hospitalisation (reimbursement)",
        "required": ["DISCHARGE_SUMMARY", "HOSPITAL_BILL", "PAYMENT_RECEIPT"],
        "optional": ["PRESCRIPTION_OR_REPORT"],
    },
    "ACCIDENT_DAMAGE": {
        "product_code": "MOTOR",
        "label": "Accident damage",
        "required": ["REPAIR_ESTIMATE", "DRIVING_LICENCE", "VEHICLE_RC"],
        "optional": ["DAMAGE_PHOTO"],
    },
    "THEFT": {
        "product_code": "MOTOR",
        "label": "Vehicle theft",
        "required": ["FIR", "VEHICLE_RC", "POLICE_FINAL_REPORT"],
        "optional": [],
    },
    "DEATH": {
        "product_code": "TERM_LIFE",
        "label": "Death of the life insured",
        "required": ["DEATH_CERTIFICATE", "NOMINEE_ID_PROOF", "BANK_PROOF"],
        "optional": ["MEDICAL_CAUSE_OF_DEATH"],
    },
}


def documents_for(claim_type: str) -> list[dict]:
    spec = CLAIM_TYPES[claim_type]
    return [
        {"doc_type": d, "label": DOC_SPECS[d]["label"], "description": DOC_SPECS[d]["description"], "required": req}
        for req, docs in ((True, spec["required"]), (False, spec["optional"]))
        for d in docs
    ]


def requirements(product_code: str | None = None) -> list[dict]:
    return [
        {"product_code": spec["product_code"], "claim_type": ct, "label": spec["label"], "documents": documents_for(ct)}
        for ct, spec in CLAIM_TYPES.items()
        if product_code is None or spec["product_code"] == product_code
    ]
