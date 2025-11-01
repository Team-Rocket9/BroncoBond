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


def has_been_in_group_before(user_ids):
    """Check if this exact combination of users has been in a group before.
    
    Args:
        user_ids: List of user IDs (should be 3-5 users)
    
    Returns:
        True if this exact group combination exists, False otherwise
    """
    if len(user_ids) < 2:
        return False
    
    # Sort user IDs for consistent comparison
    sorted_ids = sorted(user_ids)
    
    # Check if a group with these exact users exists
    existing_group = database.matches_groups.find_one({
        'user_ids': sorted_ids
    })
    
    return existing_group is not None


def generate_matches_groups(week_date=None, min_group_size=3, max_group_size=5):
    """Generate group matches (3-5 people per group) for all users.
    
    Args:
        week_date: Optional datetime for the week (defaults to current week)
        min_group_size: Minimum users per group (default 3)
        max_group_size: Maximum users per group (default 5)
    
    Returns:
        Number of groups created
    """
    week_id = get_week_id(week_date)
    
    # Check if matches for week already exist
    existing = database.matches_groups.find_one({'week_id': week_id})
    if existing:
        raise ValueError(f"Group matches for week {week_id} already exist")
    
    users = get_users()
    unmatched_users = users.copy()
    
    if len(unmatched_users) < min_group_size:
        raise ValueError(f"Not enough users to create groups (need at least {min_group_size}, have {len(unmatched_users)})")
    
    random.shuffle(unmatched_users)
    
    matched_groups = []
    used_users = set()
    
    # Strategy: Try to create groups of preferred_size first, then adjust
    preferred_size = max_group_size  # Prefer groups of 5
    
    while len(unmatched_users) - len(used_users) >= min_group_size:
        available = [u for u in unmatched_users if u not in used_users]
        
        if len(available) < min_group_size:
            break
        
        # Determine target group size based on remaining users
        remaining = len(available)
        if remaining >= preferred_size:
            target_size = preferred_size
        elif remaining >= min_group_size:
            # Use all remaining if they fit in max size
            target_size = min(remaining, max_group_size)
        else:
            break
        
        # Try to form a group that hasn't been matched before
        best_group = None
        attempts = 0
        max_attempts = 100  # Prevent infinite loops
        
        while attempts < max_attempts:
            attempts += 1
            
            # Randomly sample users for the group
            if len(available) <= target_size:
                candidate_group = available[:]
            else:
                candidate_group = random.sample(available, target_size)
            
            # Sort for consistent checking
            candidate_group = sorted(candidate_group)
            
            # Check if this group combination has been used before
            if not has_been_in_group_before(candidate_group):
                best_group = candidate_group
                break
        
        # If we didn't find a new group after max attempts, create one anyway
        if best_group is None:
            if len(available) >= target_size:
                best_group = sorted(available[:target_size])
            else:
                best_group = sorted(available[:min(len(available), max_group_size)])
        
        matched_groups.append(best_group)
        used_users.update(best_group)
    
    # Handle remaining users (less than min_group_size)
    remaining_users = [u for u in unmatched_users if u not in used_users]
    
    if len(remaining_users) > 0:
        # Try to distribute remaining users into existing groups
        # or create one last smaller group if we have at least 2 users
        if len(remaining_users) >= 2:
            # Check if we can add them to existing groups
            for user_id in remaining_users[:]:
                for group in matched_groups:
                    if len(group) < max_group_size and user_id not in group:
                        group.append(user_id)
                        used_users.add(user_id)
                        remaining_users.remove(user_id)
                        break
            
            # If there are still remaining users, create a smaller group
            if len(remaining_users) >= 2:
                # Create a smaller group (2 users is below min, but better than leaving them out)
                matched_groups.append(sorted(remaining_users))
        elif len(matched_groups) > 0:
            # Add single user to an existing group if possible
            remaining_user = remaining_users[0]
            for group in matched_groups:
                if len(group) < max_group_size:
                    group.append(remaining_user)
                    group.sort()  # Keep sorted
                    break
    
    # Create match documents
    match_docs = []
    for group in matched_groups:
        if len(group) >= 2:  # Only save groups with at least 2 members
            match_docs.append({
                'week_id': week_id,
                'user_ids': sorted(group),  # Always store sorted
                'group_size': len(group),
                'created_at': datetime.now(timezone.utc)
            })
    
    if match_docs:
        database.matches_groups.insert_many(match_docs)
        return len(match_docs)
    
    return 0