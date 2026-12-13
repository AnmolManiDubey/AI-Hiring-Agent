from .sourcing import EnhancedLinkedInSourcingAgent


class LinkedInSourcingAgent(EnhancedLinkedInSourcingAgent):
    def search_linkedin(self, job_description):
        return super().search_linkedin(job_description, use_ai_analysis=False)
