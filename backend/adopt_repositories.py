import sys

from app.database import get_user_by_email, init_db, link_repository, list_repositories

init_db()
user = get_user_by_email(sys.argv[1].lower())
if user is None:
    sys.exit("No account with that email. Register it first.")

for repo in list_repositories():
    link_repository(user["id"], repo["id"])
    print("linked", repo["id"], "->", user["email"])