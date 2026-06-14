"""
Authentication Utilities
Password validation, email validation, registration validation
"""

import re
from email_validator import validate_email, EmailNotValidError


class PasswordValidator:
    """Validate password strength"""
    
    MIN_LENGTH = 8
    COMMON_PASSWORDS = [
        'password', 'password123', '123456', '12345678',
        'qwerty', 'abc123', 'admin', 'letmein', 'welcome',
        'monkey', '1234567890', 'password1', 'test', 'test123'
    ]
    
    @staticmethod
    def validate(password):
        """
        Validate password and return (is_valid, message)
        
        Args:
            password (str): Password to validate
            
        Returns:
            tuple: (True, "Valid") or (False, "Error message")
        """
        
        # Check length
        if len(password) < PasswordValidator.MIN_LENGTH:
            return False, f"Password must be at least {PasswordValidator.MIN_LENGTH} characters"
        
        # Check for uppercase
        if not any(c.isupper() for c in password):
            return False, "Password must contain at least one uppercase letter (A-Z)"
        
        # Check for lowercase
        if not any(c.islower() for c in password):
            return False, "Password must contain at least one lowercase letter (a-z)"
        
        # Check for number
        if not any(c.isdigit() for c in password):
            return False, "Password must contain at least one number (0-9)"
        
        # Check for special character
        if not any(c in '!@#$%^&*()_+-=[]{}|;:,.<>?' for c in password):
            return False, "Password should contain a special character (!@#$%^&*)"
        
        # Check if common password
        if password.lower() in PasswordValidator.COMMON_PASSWORDS:
            return False, "This password is too common. Please choose a stronger one"
        
        return True, "Password is valid"


class EmailValidator_Custom:
    """Validate email format"""
    
    @staticmethod
    def validate(email):
        """
        Validate email format
        
        Args:
            email (str): Email to validate
            
        Returns:
            tuple: (True, normalized_email) or (False, "Error message")
        """
        try:
            # Validate and normalize email
            valid = validate_email(email)
            return True, valid.email
        except EmailNotValidError as e:
            return False, str(e)


def validate_username(username):
    """
    Validate username format
    - 3-20 characters
    - Only alphanumeric and underscore
    
    Args:
        username (str): Username to validate
        
    Returns:
        tuple: (True, "Valid") or (False, "Error message")
    """
    if len(username) < 3:
        return False, "Username must be at least 3 characters"
    if len(username) > 20:
        return False, "Username must be at most 20 characters"
    if not re.match(r'^[a-zA-Z0-9_]+$', username):
        return False, "Username can only contain letters, numbers, and underscore"
    return True, "Valid"


def validate_registration(username, email, password, password_confirm):
    """
    Validate all registration fields
    
    Args:
        username (str): Username
        email (str): Email address
        password (str): Password
        password_confirm (str): Password confirmation
        
    Returns:
        tuple: (True, None) or (False, error_message)
    """
    
    # Validate username
    is_valid, msg = validate_username(username)
    if not is_valid:
        return False, msg
    
    # Validate email
    is_valid, msg = EmailValidator_Custom.validate(email)
    if not is_valid:
        return False, f"Invalid email: {msg}"
    
    # Validate password
    is_valid, msg = PasswordValidator.validate(password)
    if not is_valid:
        return False, msg
    
    # Check passwords match
    if password != password_confirm:
        return False, "Passwords do not match"
    
    return True, None