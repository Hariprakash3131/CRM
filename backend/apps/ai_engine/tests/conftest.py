import pytest

SAMPLE_CV = """Asha Raman
Email: asha.raman@candidates.example.test | Phone: +91 90000 00001 | Chennai
Gender: Female
Date of Birth: 14-03-1996
Religion: Example-religion
Caste: Example-caste
Marital Status: Married
Photo: asha.jpg

SUMMARY
Python Developer with 3 years 4 months of experience.

SKILLS
Python, Django, REST APIs, Docker, Redis

EXPERIENCE
Bluepeak Software (fictional) - Python Developer (Jul 2023 - Present)
Built Django REST APIs used by 40 internal teams.

EDUCATION
B.E, Coastal Institute of Technology (fictional) (2022)

PROJECTS
Hiring tracker: built with Python and Django.
"""

JOB = {
    "title": "Python Developer",
    "description": "Build REST APIs with Django and MySQL.",
    "skills": [
        {"name": "Python", "required": True},
        {"name": "Django", "required": True},
        {"name": "REST APIs", "required": True},
        {"name": "MySQL", "required": True},
        {"name": "Git", "required": False},
    ],
    "min_exp_months": 24,
    "max_exp_months": 60,
    "qualification": "B.E / B.Tech / MCA",
    "location": "Chennai",
    "work_mode": "hybrid",
}

PROTECTED_VALUES = [
    "Female",
    "14-03-1996",
    "Example-religion",
    "Example-caste",
    "Married",
    "asha.jpg",
    "asha.raman@",
    "90000 00001",
]


@pytest.fixture
def capture_prompts(monkeypatch):
    """Record every message list built for the model (fake mode builds them too)."""
    from apps.ai_engine import service

    sent: list[list[dict]] = []
    original = service.build_messages

    def spy(function, variables):
        messages = original(function, variables)
        sent.append(messages)
        return messages

    monkeypatch.setattr(service, "build_messages", spy)
    return sent


@pytest.fixture
def azure_mode(settings):
    """Real (non-fake) code path with the network transport replaced by the test."""
    settings.AI_FAKE_MODE = False
    settings.AZURE_OPENAI_ENDPOINT = "https://example-resource.openai.azure.com"
    settings.AZURE_OPENAI_API_KEY = "test-key"
    settings.AZURE_OPENAI_DEPLOYMENT = "gpt-test"
    return settings
