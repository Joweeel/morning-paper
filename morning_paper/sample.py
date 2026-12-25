"""A made-up issue for tests, screenshots and `python -m morning_paper sample`."""


def sample_edition(kind="clear"):
    return {
        "title": "The Morning Paper", "date": "2026-12-25", "number": 1, "volume": 1, "inboxes": 2, "calendars": 1,
        "weather": {"summary": {"clear": "Clear", "cloud": "Cloudy", "rain": "Rain", "snow": "Snow"}[kind], "kind": kind, "high": 41},
        "lead": {"headline": "Package held at depot; signature needed by Saturday", "deck": "Fernway Parcel says a second delivery attempt failed",
                 "summary": "Bring photo ID to the Mill Street depot, or pick a new delivery day on the carrier's own site.",
                 "source": "Personal inbox · Fernway Parcel (fernway.example)"},
        "mail": [
            {"headline": "New sign-in on Notewell", "source": "Personal inbox · Notewell (notewell.example)",
             "summary": "A new phone signed in late last night. If that wasn't you, check your account settings in the app."},
            {"headline": "Lab report moved to Jan. 8", "source": "School inbox · Prof. Ortega (school.example)",
             "summary": "The class gets one more week. The upload page is already open."},
            {"headline": "Library book due Monday", "source": "School inbox · Library (school.example)",
             "summary": "The title can still be renewed online twice."},
            {"headline": "Dentist asks you to confirm Friday", "source": "Personal inbox · Elm Dental (elm.example)",
             "summary": "Reply by noon to keep the 3:15 PM slot."},
            {"headline": "Internship fair opens sign-ups", "source": "School inbox · Career Center (school.example)",
             "summary": "Places are first come, first served. Bring a printed resume."},
            {"headline": "Sam asks about weekend plans", "source": "Personal inbox · Sam (mail.example)",
             "summary": "Sam wants to know if Sunday still works for the hike."},
            {"headline": "Bus pass expires in six days", "source": "Personal inbox · City Transit (transit.example)",
             "summary": "Renew it in the transit app to keep the student rate."}],
        "also": "Two store promotions, a newsletter and a holiday greeting.",
        "events": [{"time": "9:30 AM", "title": "Study group", "place": "Video call", "sort": "09:30"},
                   {"time": "12:00 PM", "title": "Lunch with Sam", "place": "Corner Cafe", "sort": "12:00"},
                   {"time": "3:15 PM", "title": "Dentist", "place": "14 Elm St.", "sort": "15:15"},
                   {"time": "7:00 PM", "title": "Movie night", "place": "Home", "sort": "19:00"}],
        "news": [
            {"headline": "Router maker ships urgent fix", "source": "Example Tech Wire", "link": "https://example.com/1",
             "summary": "Owners of older models are told to update and restart."},
            {"headline": "City library adds Sunday hours", "source": "Sample Gazette", "link": "https://example.com/2",
             "summary": "Four branches will open at noon beginning in January."},
            {"headline": "Farm towns test shared electric buses", "source": "Sample Gazette", "link": "https://example.com/3",
             "summary": "Three councils will split the cost of the six-month trial."},
            {"headline": "Students map every tree on Mill Street", "source": "Example Science", "link": "https://example.com/4",
             "summary": "The count found 412 trees and nine that need care."},
            {"headline": "Night trains return to the coast line", "source": "Example Travel", "link": "https://example.com/5",
             "summary": "Two services a week will run through the spring."},
            {"headline": "Chess club wins regional final", "source": "Sample Gazette", "link": "https://example.com/6",
             "summary": "The team had never reached the last round before."}],
        "missing": ["Example Science could not be read"]}
