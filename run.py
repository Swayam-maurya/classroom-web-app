from app import create_app, db
from app.models import User, SubjectFile, Group, Message, Event, GroupMemberStatus, Subject, SubjectUnit, Task, Suggestion
import os
 
app = create_app()
 
# Create tables if they don't exist
with app.app_context():
    db.create_all()
 
if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    app.run(debug=True, host='0.0.0.0', port=port)
