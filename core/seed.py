"""Seed data. Every value here is copied from Sourav_Tours_and_Travels_Business_Document.docx.

INSERT OR IGNORE is used, so running the seed again never overwrites
rates or FAQs that the owner has changed in the Settings page.
"""

# (name, passengers excluding driver, standard rate Rs/km)
# Beyond-agreed-km rate is not listed here: the database computes it as standard + 1.
VEHICLES = [
    ("Innova Crysta", "6 or 7", 22),
    ("Innova Hycross", "6", 22),
    ("Kia Carens", "6", 18),
    ("Ertiga", "6", 16),
    ("Tempo Traveller", "12", 30),
    ("Urbania", "12 or 16", 40),
    ("Fortuner", "6", 45),
]

# (question, answer, keywords). Questions and answers are word-for-word from the document.
# Keywords are only a matching aid for the chat page.
FAQS = [
    ("What services do you provide?",
     "We provide chauffeur-driven local rentals, airport and railway transfers, outstation travel, "
     "and corporate or event transport. Trips are customised to your requirements.",
     "services,provide,offer,airport,railway,local,outstation,corporate,event"),
    ("Where do your trips start and where can I travel?",
     "All trips start from Delhi. Our vehicles have All India permits, and we can arrange travel "
     "across India according to your requirements.",
     "start,from,where,delhi,india,permit,travel"),
    ("Which vehicles can I book?",
     "You can choose an Innova Crysta, Innova Hycross, Kia Carens, Ertiga, Tempo Traveller, Urbania "
     "or Fortuner. Please share your passenger count so we can suggest a suitable option.",
     "vehicles,cars,which,innova,crysta,hycross,carens,ertiga,tempo,urbania,fortuner"),
    ("Are self-drive rentals available?",
     "No. All our vehicles come with a chauffeur.",
     "self-drive,self drive,selfdrive,drive myself,without driver,chauffeur"),
    ("How is my fare calculated?",
     "Your base fare is the agreed round-trip kilometres multiplied by your vehicle's rate. Rates "
     "range from ₹16/km for an Ertiga to ₹45/km for a Fortuner. We will share a quote for your "
     "chosen vehicle and route.",
     "fare,calculated,price,rate,cost,per km,kitna"),
    ("Is there a minimum daily kilometre charge?",
     "No. Billing is based on the kilometres agreed at booking, with no minimum daily kilometre "
     "requirement.",
     "minimum,daily,km,kilometre,limit"),
    ("What happens if I travel beyond the agreed kilometres?",
     "Only the additional kilometres are charged at your vehicle's standard rate plus ₹1/km. For "
     "example, extra kilometres for an Innova are ₹23/km.",
     "beyond,extra,additional km,more km,exceed"),
    ("Are tolls and other charges included?",
     "Tolls, parking, state taxes, MCD toll, driver allowance and applicable GST are additional. "
     "Night charges and extra-hour charges apply where relevant.",
     "toll,parking,gst,tax,driver allowance,night,extra hour,included"),
    ("Do you offer fixed tour packages?",
     "No. We organise each trip around your destination, dates, duration and vehicle preference. "
     "Please share your requirements for a customised quote.",
     "package,tour package,fixed,holiday"),
    ("How can I enquire or book?",
     "Call or WhatsApp +91 9958155377 or +91 9958777249, or email souravtours@hotmail.com. Share "
     "your name, mobile number, destination, travel date, pickup location in Delhi and preferred "
     "vehicle.",
     "enquire,book,booking,contact,phone,whatsapp,email,number"),
    ("How do I confirm my booking?",
     "Pay 20% of the total booking amount as token money. Your booking is confirmed once we receive "
     "this payment.",
     "confirm,token,advance,booking confirm"),
    ("When do I pay the remaining amount?",
     "Pay another 20% after pickup and the remaining 60% after the trip is completed, along with any "
     "outstanding additional charges.",
     "remaining,balance,pay later,after trip,after pickup,installment"),
    ("Which payment methods do you accept?",
     "We accept UPI, bank transfers, cash and cards.",
     "payment method,upi,bank,cash,card,pay"),
    ("Can I cancel my booking and get a refund?",
     "Yes. If you cancel before the trip starts, your token payment is fully refundable, including "
     "when cancellation is less than two days before the trip.",
     "cancel,cancellation,refund,money back"),
    # The two entries below are written by the team from the document's
    # "Local rentals and transfers" table (billed examples). Approved as FAQ on 24 Nov 2026.
    ("What is the fare for a local rental?",
     "Billed examples for a local rental of 8 hours and 80 km: Crysta ₹2,500 and Carens ₹2,500. "
     "Tolls, parking, driver allowance and applicable GST are additional. Our team "
     "will confirm the included time and distance in your quote.",
     "local rental,local,8 hours,80 km,city,full day,hourly"),
    ("What is the fare for an airport transfer?",
     "Billed examples for a Crysta airport transfer are ₹2,000 and ₹2,500, depending on the trip. "
     "Tolls, parking and applicable GST are additional. Our team will confirm the quote for your "
     "transfer.",
     "airport,airport transfer,airport drop,airport pickup,flight,terminal"),
]

# Starting canned replies for staff: (title, FAQ question). The text is that FAQ's answer, so
# every word still comes from the document. Staff can add more on the dashboard.
CANNED = [
    ("Booking confirmation (token 20%)", "How do I confirm my booking?"),
    ("Remaining payments (20% + 60%)", "When do I pay the remaining amount?"),
    ("Payment methods", "Which payment methods do you accept?"),
    ("Cancellation and refund", "Can I cancel my booking and get a refund?"),
    ("Charges not included", "Are tolls and other charges included?"),
    ("How the fare is calculated", "How is my fare calculated?"),
    ("Extra kilometres", "What happens if I travel beyond the agreed kilometres?"),
    ("No fixed packages", "Do you offer fixed tour packages?"),
]

# (name, role). Two dummy staff for the demo (Final draft, section 0, item 8)
# plus the proprietor (WIP 2 record; owner to confirm name spelling).
STAFF = [
    ("Staff A", "staff"),
    ("Staff B", "staff"),
    ("Virender Yadav", "proprietor"),
]


def seed_all(conn):
    conn.executemany(
        "INSERT OR IGNORE INTO vehicles (name, passengers, standard_rate) VALUES (?, ?, ?)",
        VEHICLES,
    )
    conn.executemany(
        "INSERT OR IGNORE INTO faqs (question, answer, keywords) VALUES (?, ?, ?)",
        FAQS,
    )
    conn.executemany("INSERT OR IGNORE INTO staff (name, role) VALUES (?, ?)", STAFF)
    # canned_replies has no unique column, so seed only into an empty table.
    if conn.execute("SELECT 1 FROM canned_replies LIMIT 1").fetchone() is None:
        answers = {q: a for q, a, _ in FAQS}
        conn.executemany("INSERT INTO canned_replies (title, text) VALUES (?, ?)",
                         [(title, answers[q]) for title, q in CANNED])
    conn.commit()
