# 🚀 LinkedIn AI Sourcing Agent

An AI-powered tool that automates the hiring pipeline — from sourcing LinkedIn profiles to scoring candidates and generating personalized outreach — using **FastAPI**, **Groq**, and **Brave Search** or **Google Custom Search**.

> ✅ **Frontend Live**: [ai-hiring-agent.vercel.app](https://ai-hiring-agent.vercel.app)
> ⚙️ **Backend API**: [Hugging Face Space](https://AMD8-Agent.hf.space)

## 🎥 Demo

▶️ [Watch on Loom](https://www.loom.com/share/10203068087242bba62e1a873da0aee9?sid=0619fcd6-34bb-4fce-a5c6-2af18e67f41f)

---

## 🧱 Tech Stack & APIs

### 🖥️ **Frontend**

* **HTML + CSS **: UI layout & styling
* **JavaScript**: Interactivity and API communication
* **Hosted on Vercel**

### ⚙️ **Backend**

* **FastAPI**: RESTful API development
* **Python**: Core logic, AI integration, data processing
* **Hosted on Hugging Face Spaces**

### 🤖 **AI & APIs**

* **Groq API** with configurable `GROQ_MODEL` for profile analysis, scoring, and outreach
* **Brave Search API** or **Google Custom Search JSON API** for publicly indexed LinkedIn profiles

### 🧪 Dev Tools

* **venv**: Python virtual environment
* **httpx** for search provider requests
* **Regex + Sets**: Fast, rule-based scoring system
* **Environment Variables (`.env`)**: Secure API key management

---

## ✨ Key Features

### 🔍 Smart Candidate Search

* Public LinkedIn profile discovery with URL validation and deduplication
* Optional Groq analysis of the search result title and snippet
* Fast Search skips Groq entirely
* Enter a role, up to six skills, location, or seniority to focus search. A role or skill can also start a search without a pasted job description.
* Zero matches return an empty result. Provider errors return a message identifying the source of the failure.

### 📊 Intelligent Scoring

* Weighted rubric: education, experience, company, location, tenure, trajectory
* AI-enhanced scoring for top candidates
* Efficient pattern matching & regex optimization

### 💬 Personalized Outreach

* Groq API-based outreach message generation
* Customized, context-aware messages
* Copy-to-clipboard enabled
* Save candidates to a shortlist in your browser and export it to CSV.

### 🖥️ Clean UI

* Modern, mobile-friendly design
* Real-time status indicators & error handling
* Animated cards, loading spinners, and smooth UX

---

## ⚙️ Hosted Deployment

| Component      | Link                                                                     |
| -------------- | ------------------------------------------------------------------------ |
| 🌐 Frontend    | [https://ai-hiring-agent.vercel.app](https://ai-hiring-agent.vercel.app) |
| ⚙️ Backend API | [https://AMD8-Agent.hf.space](https://AMD8-Agent.hf.space)               |
| 📦 API Docs    | [OpenAPI `/docs`](https://AMD8-Agent.hf.space/docs)                      |

---

## 🚀 Quick Start (Local)

### 1. Install dependencies

```bash
git clone https://github.com/AnmolManiDubey/AI-Hiring-Agent.git
cd AI-Hiring-Agent
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

### 2. Configure search and AI

Create a `.env` in the repository root.

```dotenv
SEARCH_PROVIDER=brave
BRAVE_SEARCH_API_KEY=your_brave_key
GROQ_API_KEY=your_groq_key
GROQ_MODEL=openai/gpt-oss-20b
```

Groq is optional. With no Groq key, search uses local query extraction, scoring uses the rule-based rubric, and outreach uses a template.

Existing Google customers can set `SEARCH_PROVIDER=google`, `GOOGLE_API_KEY`, and `GOOGLE_SEARCH_ENGINE_ID`. Google has closed Custom Search JSON API to new customers and lists January 1, 2027 as the transition deadline. [Google Custom Search JSON API overview](https://developers.google.com/custom-search/v1/overview)

### 3. Run locally

```bash
python -m uvicorn backend.app.enhanced_main:app --reload
```

Open [the local app](http://localhost:8000/frontend) or [the local API docs](http://localhost:8000/docs). See [DEPLOYMENT.md](./DEPLOYMENT.md) for the hosted update.

---

## 📡 API Endpoints

| Endpoint         | Method | Description                    |
| ---------------- | ------ | ------------------------------ |
| `/search`        | POST   | Candidate search with optional AI analysis |
| `/search-fast`   | POST   | Search without AI              |
| `/score`         | POST   | Candidate scoring with optional AI |
| `/score-fast`    | POST   | Rule-based scoring             |
| `/outreach`      | POST   | Generate personalized outreach |
| `/full-pipeline` | POST   | End-to-end pipeline            |
| `/health`        | GET    | API liveness and provider configuration |

Open [API Docs](https://AMD8-Agent.hf.space/docs) for full details.

---

## How it works

1. Search public LinkedIn profile URLs using the selected search provider.
2. Rank profiles using the evidence available in their titles and snippets, with optional Groq scoring.
3. Generate outreach drafts for the top five results for review and copying.

## 🙌 Contributing

1. Fork the repo
2. Create a feature branch
3. Submit a PR with clear commits

---

## 📄 License

This project is licensed under the [MIT License](./LICENSE).
