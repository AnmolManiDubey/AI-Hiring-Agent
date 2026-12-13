import logging

from .ai import groq_client, groq_model

logger = logging.getLogger(__name__)

class EnhancedOutreach:
    def __init__(self):
        self.groq_client = groq_client()

    def generate_personalized_message(self, candidate, job_description):
        """Use Groq to generate personalized outreach messages"""
        if not self.groq_client:
            return self._generate_basic_message(candidate, job_description)
        
        # Extract candidate details for personalization
        headline = candidate.get("headline", "")
        companies = candidate.get("companies", [])
        skills = candidate.get("skills", [])
        experience_years = candidate.get("experience_years", 0)
        role_level = candidate.get("role_level", "")
        industry = candidate.get("industry", "")
        
        prompt = f"""
        Generate a personalized LinkedIn outreach message for this candidate.
        
        Job Description: {job_description}
        
        Candidate Details:
        - Name: {candidate.get("name", "")}
        - Headline: {headline}
        - Companies: {', '.join(companies) if companies else 'Not specified'}
        - Skills: {', '.join(skills) if skills else 'Not specified'}
        - Experience: {str(experience_years) + " years" if experience_years else "Not specified"}
        - Role Level: {role_level}
        - Industry: {industry}
        
        Requirements:
        1. Start with a personalized greeting using their first name
        2. Reference something specific from their background (company, skills, experience)
        3. Connect it to the job opportunity
        4. Keep it professional but friendly
        5. Include a clear call-to-action
        6. Keep it under 150 words
        7. Use only stated profile facts and do not invent details
        
        Return only the message text, no additional formatting.
        """
        
        try:
            response = self.groq_client.chat.completions.create(
                model=groq_model(),
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_completion_tokens=768
            )
            
            message = response.choices[0].message.content.strip()
            
            # Clean up the message
            if message.startswith('"') and message.endswith('"'):
                message = message[1:-1]
            
            return message if message else self._generate_basic_message(candidate, job_description)
                
        except Exception as e:
            logger.info("Groq outreach failed (%s)", type(e).__name__)
            return self._generate_basic_message(candidate, job_description)

    def _generate_basic_message(self, candidate, job_description):
        """Basic message generation (fallback)"""
        name = candidate.get("name", "").split()[0] if candidate.get("name") else "there"
        headline = candidate.get("headline", "")
        
        reference = f"I came across your LinkedIn profile and noticed this in your background: {headline}" if headline else "I came across your LinkedIn profile"
        return (
            f"Hi {name}, {reference.rstrip('.')}."
            " I'd like to share a role we're hiring for. Would you be open to a brief conversation?"
        )


def generate_outreach_enhanced(scored_candidates, job_description):
    """Enhanced outreach generation using Groq API"""
    outreach_generator = EnhancedOutreach()
    messages = []
    
    for candidate in scored_candidates:
        message = outreach_generator.generate_personalized_message(candidate, job_description)
        
        messages.append({
            "candidate": candidate["name"],
            "message": message,
            "score": candidate.get("score", 0),
            "linkedin_url": candidate.get("linkedin_url", "")
        })
    
    return messages 
