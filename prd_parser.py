from typing import List, Dict
from dataclasses import dataclass
import re
from hello import UserStory  # Import UserStory from hello.py

@dataclass
class PRDFeature:
    title: str
    description: str
    acceptance_criteria: List[str]
    user_stories: List[str]

class PRDParser:
    @staticmethod
    def parse_markdown(content: str) -> List[PRDFeature]:
        """Parse PRD content in markdown format"""
        features = []
        current_feature = None
        current_section = None
        
        for line in content.split('\n'):
            line = line.strip()
            
            # Skip empty lines
            if not line:
                continue
                
            # Feature title (h2)
            if line.startswith('## '):
                if current_feature:
                    features.append(current_feature)
                current_feature = PRDFeature(
                    title=line[3:].strip(),
                    description='',
                    acceptance_criteria=[],
                    user_stories=[]
                )
                current_section = 'description'
                
            # Section headers (h3)
            elif line.startswith('### '):
                section = line[4:].lower().strip()
                if 'acceptance' in section:
                    current_section = 'acceptance_criteria'
                elif 'user stor' in section:
                    current_section = 'user_stories'
                else:
                    current_section = 'description'
                    
            # Content lines
            elif current_feature and line:
                if line.startswith('- '):
                    line = line[2:].strip()
                    
                if current_section == 'description':
                    current_feature.description += line + '\n'
                elif current_section == 'acceptance_criteria':
                    current_feature.acceptance_criteria.append(line)
                elif current_section == 'user_stories':
                    current_feature.user_stories.append(line)
        
        # Add the last feature
        if current_feature:
            features.append(current_feature)
            
        return features

    @staticmethod
    def parse_text(content: str) -> List[PRDFeature]:
        """Parse PRD content in plain text format"""
        features = []
        current_feature = None
        current_section = None
        
        for line in content.split('\n'):
            line = line.strip()
            
            # Skip empty lines
            if not line:
                continue
            
            # Feature indicators
            if line.lower().startswith('feature'):
                if current_feature:
                    features.append(current_feature)
                current_feature = PRDFeature(
                    title=line,
                    description='',
                    acceptance_criteria=[],
                    user_stories=[]
                )
                current_section = 'description'
            
            # Section indicators
            elif line.lower().startswith('acceptance criteria'):
                current_section = 'acceptance_criteria'
            elif line.lower().startswith('user stor'):
                current_section = 'user_stories'
            
            # Content lines
            elif current_feature:
                if line.startswith('- ') or line.startswith('* '):
                    line = line[2:].strip()
                    if current_section == 'acceptance_criteria':
                        current_feature.acceptance_criteria.append(line)
                    elif current_section == 'user_stories':
                        current_feature.user_stories.append(line)
                else:
                    if current_section == 'description':
                        current_feature.description += line + '\n'
        
        # Add the last feature
        if current_feature:
            features.append(current_feature)
        
        # If no features were found but there's content, create a default feature
        if not features and content.strip():
            features = [PRDFeature(
                title="Default Feature",
                description=content.strip(),
                acceptance_criteria=[],
                user_stories=[]
            )]
            
        return features

    def parse_prd_to_user_stories(self, prd_content: str, format_type: str) -> List[UserStory]:
        """Convert PRD content to UserStory objects"""
        try:
            if not prd_content:
                return []
            
            if format_type == "Markdown":
                features = self.parse_markdown(prd_content)
            else:
                features = self.parse_text(prd_content)
            
            if not features:
                # Create a default user story from the raw content
                return [UserStory(
                    id="PRD-1",
                    description=prd_content.strip(),
                    acceptance_criteria=[]
                )]
            
            user_stories = []
            for feature in features:
                # Create a user story for each feature
                story = UserStory(
                    id=f"PRD-{len(user_stories) + 1}",
                    description=f"{feature.title}\n\n{feature.description}",
                    acceptance_criteria=feature.acceptance_criteria
                )
                user_stories.append(story)
                
                # Create user stories from the feature's user stories
                for user_story in feature.user_stories:
                    story = UserStory(
                        id=f"PRD-{len(user_stories) + 1}",
                        description=user_story,
                        acceptance_criteria=[]
                    )
                    user_stories.append(story)
            
            return user_stories
        except UnicodeError as e:
            logger.error(f"Character encoding error: {str(e)}")
            raise ValueError("Invalid character encoding in PRD content. Please ensure the text is in UTF-8 format.") 