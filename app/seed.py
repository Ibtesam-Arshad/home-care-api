from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.models import (
    Appointment,
    AppointmentStatus,
    DoctorProfile,
    HospitalClinic,
    PayoutBatch,
    PayoutStatus,
    SavedDoctor,
    User,
    UserRole,
    VerificationStatus,
)


def _date_iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d")


def seed_database() -> None:
    db = SessionLocal()
    try:
        existing = db.execute(
            select(User).where(User.email == "ahmed.raza@homecare.pk")
        ).scalar_one_or_none()
        if existing is not None:
            print("Database already seeded. Skipping.")
            return

        now = datetime.now(timezone.utc)
        demo_pw = hash_password("HomeCare123")
        admin_pw = hash_password("AdminHomeCare123")

        # 1. Admin & Demo Patients
        admin = User(
            id="adm_001",
            role=UserRole.ADMIN.value,
            full_name="Home Care Administrator",
            email="admin@homecare.pk",
            phone="+92 300 0000001",
            city="Lahore",
            password_hash=admin_pw,
            has_optional_password=True,
        )
        patients = [
            User(
                id="pat_001",
                role=UserRole.PATIENT.value,
                full_name="Ali Khan",
                email="ali.khan@example.com",
                phone="+92 300 1234567",
                city="Lahore",
                password_hash=demo_pw,
                has_optional_password=True,
            ),
            User(
                id="pat_002",
                role=UserRole.PATIENT.value,
                full_name="Ayesha Tariq",
                email="ayesha.tariq@example.com",
                phone="+92 301 2345678",
                city="Lahore",
            ),
            User(
                id="pat_003",
                role=UserRole.PATIENT.value,
                full_name="Hamza Siddiqui",
                email="hamza.siddiqui@example.com",
                phone="+92 302 3456789",
                city="Lahore",
            ),
            User(
                id="pat_004",
                role=UserRole.PATIENT.value,
                full_name="Zainab Farooq",
                email="zainab.farooq@example.com",
                phone="+92 303 4567890",
                city="Lahore",
            ),
        ]
        db.add(admin)
        db.add_all(patients)

        # 2. Seeded PMDC-Verified Doctors + Clinics
        doctors_data = [
            {
                "user_id": "usr_doc_001",
                "doc_id": "doc_001",
                "name": "Dr. Ahmed Raza",
                "email": "ahmed.raza@homecare.pk",
                "phone": "+92 300 4112233",
                "city": "Lahore",
                "pmdc": "PMDC-54120-P",
                "specialty": "Cardiology",
                "title": "Senior Consultant Cardiologist",
                "qualification": "MBBS, FCPS (Cardiology)",
                "exp": 14,
                "rating": 4.9,
                "reviews": 218,
                "base_fee": 3000,
                "avail": "Today · 10:30 AM PKT",
                "iban": "PK36HABB0012345678904821",
                "clinics": [
                    ("cl_001a", "Doctors Hospital & Medical Centre", "152-G/1 Canal Bank, Johar Town", "Lahore", 3000, "Mon–Sat", "10:00 AM – 2:00 PM", ["10:30 AM", "11:30 AM", "12:30 PM", "1:30 PM"], "Sun"),
                    ("cl_001b", "Hameed Latif Hospital", "14 Abu Bakar Block, New Garden Town", "Lahore", 3500, "Mon–Fri", "5:00 PM – 8:00 PM", ["5:00 PM", "6:00 PM", "7:00 PM"], "Sat"),
                ],
            },
            {
                "user_id": "usr_doc_002",
                "doc_id": "doc_002",
                "name": "Dr. Sara Mehmood",
                "email": "sara.mehmood@homecare.pk",
                "phone": "+92 321 5544332",
                "city": "Lahore",
                "pmdc": "PMDC-61984-P",
                "specialty": "Dermatology",
                "title": "Consultant Dermatologist",
                "qualification": "MBBS, FCPS (Dermatology)",
                "exp": 9,
                "rating": 4.8,
                "reviews": 164,
                "base_fee": 2500,
                "avail": "Today · 4:00 PM PKT",
                "iban": "PK14MEZN0002140104558812",
                "clinics": [
                    ("cl_002a", "Evercare Hospital Lahore", "D1 Commercial, Nespak Society", "Lahore", 2500, "Mon–Sat", "3:00 PM – 7:00 PM", ["3:30 PM", "4:00 PM", "5:00 PM", "6:00 PM"], "Sun"),
                    ("cl_002b", "DHA Medical Centre", "Phase 5 Commercial, DHA", "Lahore", 3000, "Tue–Sat", "11:00 AM – 2:00 PM", ["11:00 AM", "12:00 PM", "1:00 PM"], "Mon"),
                ],
            },
            {
                "user_id": "usr_doc_003",
                "doc_id": "doc_003",
                "name": "Dr. Bilal Qureshi",
                "email": "bilal.qureshi@homecare.pk",
                "phone": "+92 333 9988776",
                "city": "Karachi",
                "pmdc": "PMDC-48219-S",
                "specialty": "Neurology",
                "title": "Consultant Neurologist",
                "qualification": "MBBS, FCPS (Neurology)",
                "exp": 12,
                "rating": 4.9,
                "reviews": 132,
                "base_fee": 3500,
                "avail": "Tomorrow · 11:00 AM PKT",
                "iban": "PK52UNIL0109000244551903",
                "clinics": [
                    ("cl_003a", "South City Hospital", "St-1 Shahrah-e-Firdousi, Clifton", "Karachi", 3500, "Mon–Sat", "10:00 AM – 1:00 PM", ["10:30 AM", "11:00 AM", "12:00 PM"], "Sun"),
                    ("cl_003b", "Ziauddin Hospital Clifton", "4/B Shahrah-e-Ghalib, Block 6 Clifton", "Karachi", 4000, "Mon–Thu", "6:00 PM – 8:30 PM", ["6:00 PM", "7:00 PM", "8:00 PM"], "Fri"),
                ],
            },
            {
                "user_id": "usr_doc_004",
                "doc_id": "doc_004",
                "name": "Dr. Hina Farooq",
                "email": "hina.farooq@homecare.pk",
                "phone": "+92 345 1122990",
                "city": "Islamabad",
                "pmdc": "PMDC-70312-I",
                "specialty": "Pediatrics",
                "title": "Child Specialist & Pediatrician",
                "qualification": "MBBS, DCH, FCPS (Pediatrics)",
                "exp": 10,
                "rating": 4.8,
                "reviews": 189,
                "base_fee": 2200,
                "avail": "Today · 5:30 PM PKT",
                "iban": "PK88ALFH0021100645123098",
                "clinics": [
                    ("cl_004a", "Maroof International Hospital", "10th Avenue, F-10 Markaz", "Islamabad", 2200, "Mon–Sat", "4:00 PM – 8:00 PM", ["4:30 PM", "5:30 PM", "6:30 PM", "7:30 PM"], "Sun"),
                    ("cl_004b", "Shifa Clinic F-7", "Jinnah Super Market, F-7", "Islamabad", 2700, "Mon–Fri", "11:00 AM – 2:00 PM", ["11:00 AM", "12:00 PM", "1:00 PM"], "Sat"),
                ],
            },
            {
                "user_id": "usr_doc_005",
                "doc_id": "doc_005",
                "name": "Dr. Usman Tariq",
                "email": "usman.tariq@homecare.pk",
                "phone": "+92 301 7766554",
                "city": "Sargodha",
                "pmdc": "PMDC-66510-P",
                "specialty": "Dentistry",
                "title": "Restorative & Cosmetic Dentist",
                "qualification": "BDS, FCPS (Operative Dentistry)",
                "exp": 8,
                "rating": 4.7,
                "reviews": 97,
                "base_fee": 1500,
                "avail": "Today · 6:00 PM PKT",
                "iban": "PK21MUCB0004512008945110",
                "clinics": [
                    ("cl_005a", "Sargodha Dental & Implant Centre", "University Road, Satellite Town", "Sargodha", 1500, "Mon–Sat", "4:00 PM – 9:00 PM", ["4:30 PM", "6:00 PM", "7:00 PM", "8:00 PM"], "Sun"),
                    ("cl_005b", "Cantonment Medical Complex", "Club Road, Cantonment", "Sargodha", 2000, "Mon–Fri", "10:00 AM – 1:00 PM", ["10:00 AM", "11:00 AM", "12:00 PM"], "Sat"),
                ],
            },
            {
                "user_id": "usr_doc_006",
                "doc_id": "doc_006",
                "name": "Dr. Kamran Siddiqui",
                "email": "kamran.siddiqui@homecare.pk",
                "phone": "+92 302 8899001",
                "city": "Rawalpindi",
                "pmdc": "PMDC-51208-P",
                "specialty": "General Physician",
                "title": "Internal Medicine & Family Physician",
                "qualification": "MBBS, FCPS (Medicine)",
                "exp": 16,
                "rating": 4.9,
                "reviews": 274,
                "base_fee": 1800,
                "avail": "Today · 12:00 PM PKT",
                "iban": "PK74ABPA0010054312098711",
                "clinics": [
                    ("cl_006a", "Bahria International Clinic", "Civic Center, Phase 4, Bahria Town", "Rawalpindi", 1800, "Mon–Sat", "10:00 AM – 2:00 PM", ["10:30 AM", "12:00 PM", "1:00 PM"], "Sun"),
                    ("cl_006b", "Saddar Health Care Hospital", "Bank Road, Saddar", "Rawalpindi", 2200, "Mon–Fri", "5:30 PM – 8:30 PM", ["5:30 PM", "6:30 PM", "7:30 PM"], "Sat"),
                ],
            },
        ]

        for d in doctors_data:
            doc_user = User(
                id=d["user_id"],
                role=UserRole.DOCTOR.value,
                full_name=d["name"],
                email=d["email"],
                phone=d["phone"],
                city=d["city"],
                password_hash=demo_pw,
                has_optional_password=True,
            )
            doc_profile = DoctorProfile(
                id=d["doc_id"],
                user_id=d["user_id"],
                pmdc_number=d["pmdc"],
                specialty=d["specialty"],
                title=d["title"],
                qualification=d["qualification"],
                experience_years=d["exp"],
                rating=d["rating"],
                review_count=d["reviews"],
                base_fee_pkr=d["base_fee"],
                availability_label=d["avail"],
                verification_status=VerificationStatus.APPROVED.value,
                registration_fee_paid=True,
                accepting_bookings=True,
                bank_name="HBL (Habib Bank Limited)",
                account_title=d["name"],
                iban=d["iban"],
            )
            db.add(doc_user)
            db.add(doc_profile)

            for cid, cname, caddr, ccity, cfee, cdays, chours, cslots, cclosed in d["clinics"]:
                db.add(
                    HospitalClinic(
                        id=cid,
                        doctor_id=d["doc_id"],
                        name=cname,
                        address=caddr,
                        city=ccity,
                        fee_pkr=cfee,
                        days_label=cdays,
                        hours_label=chours,
                        slots_pkt=cslots,
                        closed_weekday=cclosed,
                        is_active=True,
                    )
                )

        db.flush()

        # 3. Saved Doctor for Demo Patient
        db.add(SavedDoctor(patient_id="pat_001", doctor_id="doc_001"))

        # 4. Seeded Appointments (matching Flutter prototype)
        appointments = [
            Appointment(
                id="apt_100",
                patient_id="pat_002",
                doctor_id="doc_001",
                clinic_id="cl_001b",
                hospital_name="Hameed Latif Hospital",
                address="14 Abu Bakar Block, New Garden Town",
                city="Lahore",
                date_iso=_date_iso(now + timedelta(days=1)),
                time_slot_pkt="6:00 PM",
                fee_pkr=3500,
                visit_reason="Mild chest tightness & cholesterol review",
                status=AppointmentStatus.REQUESTED.value,
                paid=False,
                platform_commission_pkr=175.0,
                doctor_net_payout_pkr=3325.0,
                requested_at=now - timedelta(hours=2),
                expires_at=now + timedelta(hours=22),
            ),
            Appointment(
                id="apt_101",
                patient_id="pat_001",
                doctor_id="doc_001",
                clinic_id="cl_001a",
                hospital_name="Doctors Hospital & Medical Centre",
                address="152-G/1 Canal Bank, Johar Town",
                city="Lahore",
                date_iso=_date_iso(now + timedelta(days=1)),
                time_slot_pkt="11:30 AM",
                fee_pkr=3000,
                visit_reason="Routine blood pressure & ECG follow-up",
                status=AppointmentStatus.APPROVED.value,
                paid=False,
                platform_commission_pkr=150.0,
                doctor_net_payout_pkr=2850.0,
                requested_at=now - timedelta(hours=3),
                expires_at=now + timedelta(hours=21),
            ),
            Appointment(
                id="apt_104",
                patient_id="pat_003",
                doctor_id="doc_001",
                clinic_id="cl_001a",
                hospital_name="Doctors Hospital & Medical Centre",
                address="152-G/1 Canal Bank, Johar Town",
                city="Lahore",
                date_iso=_date_iso(now),
                time_slot_pkt="12:30 PM",
                fee_pkr=3000,
                visit_reason="Post-angiography 3-month cardiac checkup",
                status=AppointmentStatus.CONFIRMED.value,
                paid=True,
                payment_method="JazzCash",
                platform_commission_pkr=150.0,
                doctor_net_payout_pkr=2850.0,
                requested_at=now - timedelta(days=1),
                expires_at=now,
                paid_at=now - timedelta(hours=12),
            ),
            Appointment(
                id="apt_105",
                patient_id="pat_004",
                doctor_id="doc_001",
                clinic_id="cl_001b",
                hospital_name="Hameed Latif Hospital",
                address="14 Abu Bakar Block, New Garden Town",
                city="Lahore",
                date_iso=_date_iso(now - timedelta(days=3)),
                time_slot_pkt="5:00 PM",
                fee_pkr=3500,
                visit_reason="Echocardiogram report consultation",
                status=AppointmentStatus.COMPLETED.value,
                paid=True,
                payment_method="Debit / Credit Card",
                platform_commission_pkr=175.0,
                doctor_net_payout_pkr=3325.0,
                requested_at=now - timedelta(days=5),
                expires_at=now - timedelta(days=4),
                paid_at=now - timedelta(days=4),
            ),
            Appointment(
                id="apt_102",
                patient_id="pat_001",
                doctor_id="doc_002",
                clinic_id="cl_002b",
                hospital_name="DHA Medical Centre",
                address="Phase 5 Commercial, DHA",
                city="Lahore",
                date_iso=_date_iso(now + timedelta(days=2)),
                time_slot_pkt="12:00 PM",
                fee_pkr=3000,
                visit_reason="Seasonal skin allergy checkup",
                status=AppointmentStatus.REQUESTED.value,
                paid=False,
                platform_commission_pkr=150.0,
                doctor_net_payout_pkr=2850.0,
                requested_at=now - timedelta(hours=1),
                expires_at=now + timedelta(hours=23),
            ),
            Appointment(
                id="apt_103",
                patient_id="pat_001",
                doctor_id="doc_006",
                clinic_id="cl_006a",
                hospital_name="Bahria International Clinic",
                address="Civic Center, Phase 4, Bahria Town",
                city="Rawalpindi",
                date_iso=_date_iso(now - timedelta(days=4)),
                time_slot_pkt="12:00 PM",
                fee_pkr=1800,
                visit_reason="Annual general wellness checkup",
                status=AppointmentStatus.COMPLETED.value,
                paid=True,
                payment_method="Easypaisa",
                platform_commission_pkr=90.0,
                doctor_net_payout_pkr=1710.0,
                requested_at=now - timedelta(days=6),
                expires_at=now - timedelta(days=5),
                paid_at=now - timedelta(days=5),
            ),
        ]
        db.add_all(appointments)

        # 5. Historical Weekly Payout Batches for Dr. Ahmed Raza
        payouts = [
            PayoutBatch(
                id="pay_003",
                doctor_id="doc_001",
                period_label="Mon, Dec 14 · Weekly Batch",
                visits_count=2,
                gross_pkr=6000,
                commission_pkr=300.0,
                refund_adjustments_pkr=0.0,
                net_pkr=5700.0,
                status=PayoutStatus.PAID.value,
                masked_bank_account="HBL •••• 4821",
                paid_at=now - timedelta(days=6),
            ),
            PayoutBatch(
                id="pay_002",
                doctor_id="doc_001",
                period_label="Mon, Dec 07 · Weekly Batch",
                visits_count=3,
                gross_pkr=9000,
                commission_pkr=450.0,
                refund_adjustments_pkr=0.0,
                net_pkr=8550.0,
                status=PayoutStatus.PAID.value,
                masked_bank_account="HBL •••• 4821",
                paid_at=now - timedelta(days=13),
            ),
            PayoutBatch(
                id="pay_001",
                doctor_id="doc_001",
                period_label="Mon, Nov 30 · Weekly Batch",
                visits_count=2,
                gross_pkr=6500,
                commission_pkr=325.0,
                refund_adjustments_pkr=0.0,
                net_pkr=6175.0,
                status=PayoutStatus.PAID.value,
                masked_bank_account="HBL •••• 4821",
                paid_at=now - timedelta(days=20),
            ),
        ]
        db.add_all(payouts)

        db.commit()
        print("Seeded Home Care database successfully (6 doctors, 12 clinics, 4 patients, 1 admin, 6 appointments, 3 payouts).")
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()