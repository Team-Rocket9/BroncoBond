import database
import random
from datetime import datetime, timezone

def get_users():
    """Get all users from the database"""
    return [user['_id'] for user in database.users.find({}, {'_id': 1})]

def get_week_id(date=None):
    if date is None:
        date = datetime.now(timezone.utc)
    return f"{date.year}-W{date.isocalendar()[1]:02d}"

def has_been_matched_before(user1_id, user2_id):
    """check if two users have been matched before"""
    id1, id2 = sorted([user1_id, user2_id])

    return database.matches_pairs.find_one({
        'user1_id': id1,
        'user2_id': id2
    }) is not None

def generate_matches_pairs(week_date=None):
    "generate matches pairs for all users"
    week_id = get_week_id(week_date)

    #check if matches for week already exist
    exisiting = database.matches_pairs.find_one({'week_id': week_id})
    if exisiting:
        raise ValueError(f"Matches for week {week_id} already exist")

    users = get_users()
    unmatched_users = users.copy()

    if len(unmatched_users) < 2:
        raise ValueError("Not enough users to create matches")

    random.shuffle(unmatched_users)

    matched_pairs = []

    #find pairs that have never been matched before
    used_users = set()
    for i in range(len(unmatched_users)):
        if unmatched_users[i] in used_users:
            continue

        for j in range(i+1, len(unmatched_users)):
            if unmatched_users[j] in used_users:
                continue

            user1_id = unmatched_users[i]
            user2_id = unmatched_users[j]

            if not has_been_matched_before(user1_id, user2_id):
                matched_pairs.append((user1_id, user2_id))
                used_users.add(user1_id)
                used_users.add(user2_id)
                break

    #match remaining users
    remaining_users = [user for user in unmatched_users if user not in used_users]
    for i in range(0, len(remaining_users)-1, 2):
        matched_pairs.append((remaining_users[i], remaining_users[i+1]))

    #handle odd case
    if len(remaining_users) % 2 != 0:
        counter = database.get_next_counter("match_counter", len(users))
        other_matching_user = database.users.find().skip(counter).limit(1)[0]
        other_matching_user_id = other_matching_user['_id']

        left_user_id = remaining_users[len(remaining_users)-1]

        matched_pairs.append((other_matching_user_id, left_user_id))
    
    match_doc = []
    for user1_id, user2_id in matched_pairs:
        id1, id2 = sorted([user1_id, user2_id])
        match_doc.append({
            'week_id': week_id,
            'user1_id': id1,
            'user2_id': id2,
            'created_at': datetime.now(timezone.utc)
        })

    if match_doc:
        database.matches_pairs.insert_many(match_doc)