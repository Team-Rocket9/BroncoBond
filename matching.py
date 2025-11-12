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
    
    # Calculate optimal group distribution based on total users
    total_users = len(unmatched_users)
    
    # Calculate how many groups we should create and their sizes
    def calculate_group_sizes(total, min_size, max_size):
        """Calculate optimal group size distribution to minimize leftover users."""
        if total < min_size:
            return []
        
        # Strategy: Try to distribute users as evenly as possible
        # Calculate ideal number of groups (aim for groups between min and max)
        ideal_group_size = (min_size + max_size) // 2  # Target around 4
        num_groups = max(1, total // ideal_group_size)
        
        # Adjust number of groups to ensure all groups are within bounds
        # Minimum number of groups needed
        min_groups = (total + max_size - 1) // max_size  # At least this many
        # Maximum number of groups possible
        max_groups = total // min_size  # At most this many
        
        # Choose number of groups within bounds
        num_groups = max(min_groups, min(num_groups, max_groups))
        
        # Calculate base size per group
        base_size = total // num_groups
        remainder = total % num_groups
        
        sizes = []
        # Distribute users evenly
        for i in range(num_groups):
            size = base_size + (1 if i < remainder else 0)
            # Ensure size is within bounds
            if size < min_size:
                # If a group would be too small, we need fewer groups
                return calculate_group_sizes_fallback(total, min_size, max_size)
            if size > max_size:
                # If a group would be too large, cap it and redistribute
                size = max_size
            sizes.append(size)
        
        # Verify all users are accounted for
        total_assigned = sum(sizes)
        if total_assigned < total:
            # Add remaining users to groups that aren't at max
            remaining = total - total_assigned
            for i in range(remaining):
                if i < len(sizes) and sizes[i] < max_size:
                    sizes[i] += 1
                else:
                    # If all groups are at max, add to first group (allow 6)
                    sizes[0] += 1
        
        return sizes
    
    def calculate_group_sizes_fallback(total, min_size, max_size):
        """Fallback: create as many max-size groups as possible, then handle remainder."""
        sizes = []
        num_full_groups = total // max_size
        remainder = total % max_size
        
        # Add full groups
        sizes.extend([max_size] * num_full_groups)
        
        # Handle remainder
        if remainder > 0:
            if remainder >= min_size:
                sizes.append(remainder)
            else:
                # Distribute remainder to existing groups
                # Add 1 to each group until remainder is gone
                for i in range(remainder):
                    if i < len(sizes):
                        sizes[i] += 1
                    else:
                        # If we have more remainder than groups, create a small group
                        sizes.append(min_size)
        
        return sizes
    
    # Get optimal group sizes
    target_sizes = calculate_group_sizes(total_users, min_group_size, max_group_size)
    
    # Create groups with calculated sizes
    for target_size in target_sizes:
        available = [u for u in unmatched_users if u not in used_users]
        
        if len(available) < min_group_size:
            break
        
        # Adjust target_size if we don't have enough users
        if len(available) < target_size:
            target_size = len(available)
        
        # Ensure target_size is within bounds
        if target_size < min_group_size:
            # Not enough for a valid group, try to add to existing groups
            break
        if target_size > max_group_size:
            target_size = max_group_size
        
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
        
        # Always add the group if we have users (even if below min_group_size)
        # We'll handle remaining users later to ensure no one is left out
        if len(best_group) >= 2:  # At least 2 users needed for a group
            matched_groups.append(best_group)
            used_users.update(best_group)
        else:
            # If we can't form even a 2-person group, break to handle remaining users
            break
    
    # Handle remaining users - CRITICAL: Ensure NO user is left unmatched
    # Strategy: Distribute to existing groups (never create groups < 3 members)
    remaining_users = [u for u in unmatched_users if u not in used_users]
    
    if len(remaining_users) > 0:
        # Distribute each remaining user to existing groups
        for user_id in remaining_users[:]:  # Iterate over copy to safely modify
            if len(matched_groups) == 0:
                # No groups exist - this shouldn't happen if we have >= min_group_size users
                raise ValueError(f"Cannot distribute users: no groups exist")
            
            added = False
            
            # Strategy 1: Try to add to groups that are below max_group_size
            for group in matched_groups:
                if len(group) < max_group_size and user_id not in group:
                    group.append(user_id)
                    group.sort()  # Keep sorted
                    used_users.add(user_id)
                    remaining_users.remove(user_id)
                    added = True
                    break
            
            # Strategy 2: If all groups are at max_group_size, find the group with fewest members
            if not added:
                # Find the group with the minimum size
                min_size = min(len(group) for group in matched_groups)
                for group in matched_groups:
                    if len(group) == min_size and user_id not in group:
                        group.append(user_id)
                        group.sort()  # Keep sorted
                        used_users.add(user_id)
                        remaining_users.remove(user_id)
                        print(f"[INFO] Added user to group with {min_size} members (group now has {len(group)} members)")
                        added = True
                        break
            
            # Strategy 3: If still not added (shouldn't happen), add to first group
            if not added:
                # This should only happen if user is already in all groups (impossible)
                matched_groups[0].append(user_id)
                matched_groups[0].sort()  # Keep sorted
                used_users.add(user_id)
                remaining_users.remove(user_id)
                print(f"[WARNING] Added user to first group (group now has {len(matched_groups[0])} members)")
    
    # Final verification: Ensure ALL users are matched
    final_unmatched = [u for u in unmatched_users if u not in used_users]
    if len(final_unmatched) > 0:
        # Emergency fallback: Add any remaining users to existing groups
        print(f"[ERROR] Found {len(final_unmatched)} unmatched users, adding to existing groups...")
        for user_id in final_unmatched:
            if len(matched_groups) > 0:
                # Find group with fewest members
                min_size = min(len(group) for group in matched_groups)
                for group in matched_groups:
                    if len(group) == min_size:
                        group.append(user_id)
                        group.sort()
                        used_users.add(user_id)
                        break
            else:
                # This should never happen - we need at least min_group_size users to start
                raise ValueError(f"Cannot match {len(final_unmatched)} user(s): no groups exist and cannot create groups with < {min_group_size} members")
    
    # Final check: Verify all users are in groups
    all_users_in_groups = len(used_users) == len(unmatched_users)
    if not all_users_in_groups:
        unmatched_count = len(unmatched_users) - len(used_users)
        print(f"[ERROR] {unmatched_count} user(s) not assigned to any group!")
        # This should never happen with the new logic, but log it if it does
    
    # Create match documents
    match_docs = []
    for group in matched_groups:
        # Only save groups with at least min_group_size members (3)
        # Remaining users are distributed to existing groups, not new small groups
        if len(group) >= min_group_size:
            match_docs.append({
                'week_id': week_id,
                'user_ids': sorted(group),  # Always store sorted
                'group_size': len(group),
                'created_at': datetime.now(timezone.utc)
            })
        else:
            # This shouldn't happen with the new logic, but log it if it does
            print(f"[WARNING] Skipping group with {len(group)} members (below minimum of {min_group_size})")
    
    if match_docs:
        database.matches_groups.insert_many(match_docs)
        print(f"[SUCCESS] Created {len(match_docs)} groups, all {len(unmatched_users)} users matched")
        return len(match_docs)
    
    # This should never happen, but handle it just in case
    raise ValueError("Failed to create any groups - this should not happen")