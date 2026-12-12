"""How each scheme changes a person's life, in plain spoken words.

`when` is "now" (helps today), "future" (protects or builds later) or "both". The voice and chat
agents use this to explain why a scheme matters, not just what it is."""

HELP = {
    # Health
    "pmjay": ("both", "If anyone in your family falls seriously ill, the hospital bill up to 5 lakh rupees a year is paid for you, so you never have to sell land or borrow money for treatment."),
    "jsy": ("now", "When a baby is born in a government hospital, you get cash in your hand to help with the costs of delivery."),
    "jssk": ("now", "Delivery, medicines, tests and even food in the hospital are completely free, so mother and baby are safe without any expense."),
    "janaushadhi": ("now", "Your regular medicines cost half or even less, so you save money every single month."),
    "ran": ("now", "For a life-threatening illness, the government gives one-time money for treatment, so the family is not crushed by the cost."),
    "dialysis": ("now", "Dialysis is free at the district hospital, which saves thousands of rupees every month."),
    "rbsk": ("both", "Your child's health is checked for free and any illness or disability found is treated for free, so they grow up strong."),
    # Housing
    "pmay_g": ("both", "You get money to build a strong pucca house, so your family is safe from rain and has a home that lasts for generations."),
    "pmay_u": ("both", "You get help to build or buy your own house in the town, and your home loan becomes cheaper."),
    "ujjwala": ("now", "You get a free gas connection and stove, so cooking is quicker and there is no smoke hurting your eyes and lungs."),
    "surya_ghar": ("both", "Solar panels on your roof give you free electricity, which cuts your bill every month for many years."),
    # Food
    "pmgkay": ("now", "You get free rice or wheat every month from the ration shop, so your family always has food and you save money."),
    # Agriculture
    "pm_kisan": ("now", "Six thousand rupees comes straight into your bank account every year, in three parts, to help with seeds and farm costs."),
    "pm_kmy": ("future", "You put in a small amount every month now, and after 60 you get 3,000 rupees every month as pension, so you are not dependent on anyone in old age."),
    "pmfby": ("both", "If drought, flood or pests destroy your crop, insurance pays you, so one bad season does not push you into debt."),
    "kcc": ("now", "You get farm loans at very low interest, so you never need to go to a moneylender for seeds and fertiliser."),
    "soil_health": ("now", "Your soil is tested free and you learn exactly which fertiliser to use, which saves money and increases your harvest."),
    "pm_kusum": ("both", "You get a solar water pump at a big discount, so irrigation becomes almost free and you do not depend on diesel or power cuts."),
    # Pension
    "ignoaps": ("now", "You get a pension every month in old age, a regular income that is yours."),
    "ignwps": ("now", "As a widow you get money every month, a steady support that is in your own name."),
    "nfbs": ("now", "If the main earning member of the family passes away, the family gets 20,000 rupees at once to manage that hard time."),
    "apy": ("future", "A small amount every month now gives you a guaranteed pension of 1,000 to 5,000 rupees a month after 60, for the rest of your life."),
    "pm_sym": ("future", "You save a little each month and the government adds the same amount, so after 60 you get 3,000 rupees every month."),
    "nps_traders": ("future", "As a small shopkeeper you save a little each month, the government adds the same, and after 60 you get 3,000 rupees every month."),
    # Disability
    "igndps": ("now", "You get money every month as disability pension, a regular support in your own name."),
    "udid": ("both", "One card proves your disability everywhere, and opens the door to every disability benefit, concession and job reservation."),
    "adip": ("now", "You get a wheelchair, hearing aid, tricycle or artificial limb free or at low cost, so you can move and work more easily."),
    "pwd_scholarship": ("future", "Your studies are paid for with a scholarship, so disability never stops your education."),
    # Employment
    "e_shram": ("both", "A free card registers you as a worker, gives you accident insurance, and makes it easier to get future government help."),
    "mgnrega": ("now", "Your household can get up to 100 days of paid work in the village every year, so there is income even when there is no farm work."),
    "pmkvy": ("future", "You learn a skill for free and get a certificate, which helps you get a better job and higher pay."),
    "ddugky": ("future", "Free training with stay and food, and then a job offer, so a young person in the family can start earning well."),
    "pm_internship": ("future", "A year of work in a big company with monthly money, which opens the door to a good career."),
    # Senior citizens
    "scss": ("both", "Your savings stay completely safe with the government and earn good interest every three months, a regular income in old age."),
    "rvy": ("now", "You get walking sticks, hearing aids, spectacles or a wheelchair free, so daily life becomes easier."),
    # Banking & insurance
    "pmjdy": ("both", "A free bank account with no minimum balance, so government money comes directly to you, plus accident cover for your family."),
    "pmsby": ("future", "For just 20 rupees a year, your family gets 2 lakh rupees if an accident happens to you. It protects them when you cannot."),
    "pmjjby": ("future", "For about 436 rupees a year, your family gets 2 lakh rupees if something happens to you, so they are not left without support."),
    # Women & child
    "ssy": ("future", "You save for your daughter in a high-interest account, so when she grows up there is money ready for her studies and marriage."),
    "pmmvy": ("now", "You get 5,000 rupees for your first baby, and 6,000 if the second is a girl, to eat well and rest during pregnancy."),
    "icds": ("both", "Your small children and you get free nutritious food, vaccines and check-ups at the anganwadi, so they grow up healthy."),
    "nrlm": ("both", "By joining a women's self-help group you get low-interest loans and training to start your own small business and earn yourself."),
    "one_stop": ("now", "If any woman faces violence, she gets free shelter, medical, legal and police help in one place. Call 181."),
    "bbbp": ("future", "It helps protect and educate your daughter, and links you to savings schemes for her future."),
    # Education
    "post_matric": ("future", "College fees and a monthly allowance are paid, so your child can study after class 10 without money worries."),
    "pre_matric": ("future", "Your child gets a scholarship every year in classes 9 and 10, so they can keep going to school."),
    "nmmss": ("future", "A bright child gets 12,000 rupees every year from class 9 to 12, to keep studying."),
    "csss": ("future", "A good student gets yearly scholarship money during college, so higher studies are affordable."),
    "vidyalaxmi": ("future", "Education loans without any guarantee for top colleges, so a bright child can study anywhere."),
    "pm_poshan": ("now", "Your child gets a free hot meal every school day, which keeps them healthy and in school."),
    "rte": ("future", "Free schooling from class 1 to 8, and free seats even in private schools, so every child gets a good start."),
    "samagra": ("now", "Free textbooks and school uniforms every year, so school costs you less."),
    "inspire_manak": ("future", "A child with a science idea gets 10,000 rupees and recognition, which can start a bright future."),
    "nos": ("future", "Studies abroad for a master's or PhD are funded, opening a big future."),
    # Business & loans
    "pm_vishwakarma": ("both", "As a craftsperson you get a toolkit voucher, paid training and cheap loans, so you can grow your work and earn more."),
    "pm_svanidhi": ("now", "A street vendor gets a small loan without any guarantee to buy stock, and paying on time unlocks bigger loans."),
    "mudra": ("both", "You can get a business loan without giving any guarantee, to start or grow your shop or small business."),
    "standup": ("future", "Big bank loans to start your own enterprise, so you can become a business owner."),
    "pmegp": ("future", "The government pays a part of your loan as subsidy when you start a new small business."),
    "cgtmse": ("both", "Your business loan needs no property as guarantee, because the government guarantees it for you."),
    "udyam": ("both", "A free business registration that makes loans, subsidies and government orders easier to get."),
}

WHEN_WORDS = {"now": "helps you right now", "future": "secures your future", "both": "helps now and in the future"}


def how_it_helps(scheme_id: str) -> tuple[str, str]:
    """Returns (when, sentence). Falls back to a neutral sentence for any scheme not listed."""
    return HELP.get(scheme_id, ("now", "It gives you direct help from the government."))
