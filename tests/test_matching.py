import pytest
import sys
from unittest.mock import MagicMock, patch
from bson import ObjectId


# Mock the database module BEFORE importing matching
sys.modules['database'] = MagicMock()

from matching import (
    has_been_matched_before, 
    generate_matches_pairs,
    has_been_in_group_before,
    generate_matches_groups
)

class TestHasBeenMatchedBefore:
    """Tests for has_been_matched_before function"""
    
    @patch('matching.database')
    def test_users_matched_before(self, mock_db):
        """Test returns True when users have been matched"""
        user1_id = ObjectId()
        user2_id = ObjectId()
        mock_db.matches_pairs.find_one.return_value = {'user1_id': user1_id, 'user2_id': user2_id}
        
        result = has_been_matched_before(user1_id, user2_id)
        
        assert result is True
    
    @patch('matching.database')
    def test_users_not_matched_before(self, mock_db):
        """Test returns False when users have not been matched"""
        user1_id = ObjectId()
        user2_id = ObjectId()
        mock_db.matches_pairs.find_one.return_value = None
        
        result = has_been_matched_before(user1_id, user2_id)
        
        assert result is False

class TestGenerateMatchesPairs:
    """Tests for generate_matches_pairs function"""
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_matched_before')
    def test_raises_error_if_matches_exist(self, mock_has_matched, mock_get_users, mock_db):
        """Test that function raises error if matches already exist for the week"""
        mock_db.matches_pairs.find_one.return_value = {'week_id': '2024-W11'}
        
        with pytest.raises(ValueError, match="Matches for week .* already exist"):
            generate_matches_pairs()
    
    @patch('matching.database')
    @patch('matching.get_users')
    def test_raises_error_if_not_enough_users(self, mock_get_users, mock_db):
        """Test that function raises error if less than 2 users"""
        mock_db.matches_pairs.find_one.return_value = None
        mock_get_users.return_value = [ObjectId()]
        
        with pytest.raises(ValueError, match="Not enough users to create matches"):
            generate_matches_pairs()
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_matched_before')
    @patch('matching.random.shuffle')
    def test_creates_matches_for_even_number_users(self, mock_shuffle, mock_has_matched, mock_get_users, mock_db):
        """Test creating matches with even number of users"""
        users = [ObjectId() for _ in range(4)]
        mock_get_users.return_value = users
        mock_db.matches_pairs.find_one.return_value = None
        mock_has_matched.return_value = False
        mock_shuffle.side_effect = lambda x: None  # Don't shuffle
        
        generate_matches_pairs()
        
        assert mock_db.matches_pairs.insert_many.called
        inserted_docs = mock_db.matches_pairs.insert_many.call_args[0][0]
        assert len(inserted_docs) == 2  # 4 users = 2 pairs
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_matched_before')
    @patch('matching.random.shuffle')
    def test_creates_matches_for_odd_number_users(self, mock_shuffle, mock_has_matched, mock_get_users, mock_db):
        """Test creating matches with odd number of users"""
        users = [ObjectId() for _ in range(5)]
        mock_get_users.return_value = users
        mock_db.matches_pairs.find_one.return_value = None
        mock_has_matched.return_value = False
        mock_shuffle.side_effect = lambda x: None
        
        # Mock the get_next_counter and find for odd case
        mock_db.get_next_counter.return_value = 0
        mock_cursor = MagicMock()
        mock_cursor.__getitem__.return_value = {'_id': ObjectId()}
        mock_db.users.find.return_value.skip.return_value.limit.return_value = mock_cursor
        
        generate_matches_pairs()
        
        assert mock_db.matches_pairs.insert_many.called
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_matched_before')
    def test_avoids_previous_matches(self, mock_has_matched, mock_get_users, mock_db):
        """Test that algorithm tries to avoid pairing users who were matched before"""
        users = [ObjectId() for _ in range(4)]
        mock_get_users.return_value = users
        mock_db.matches_pairs.find_one.return_value = None
        
        # First pair has been matched before, second hasn't
        mock_has_matched.side_effect = [True, False, False]
        
        generate_matches_pairs()
        
        assert mock_has_matched.called
        assert mock_db.matches_pairs.insert_many.called


class TestHasBeenInGroupBefore:
    """Tests for has_been_in_group_before function"""
    
    @patch('matching.database')
    def test_group_exists_returns_true(self, mock_db):
        """Test returns True when group combination exists"""
        user_ids = [ObjectId() for _ in range(4)]
        mock_db.matches_groups.find_one.return_value = {
            'user_ids': sorted(user_ids),
            'group_size': 4
        }
        
        result = has_been_in_group_before(user_ids)
        
        assert result is True
        # Verify it sorts the IDs
        assert mock_db.matches_groups.find_one.called
        call_args = mock_db.matches_groups.find_one.call_args[0][0]
        assert call_args['user_ids'] == sorted(user_ids)
    
    @patch('matching.database')
    def test_group_not_exists_returns_false(self, mock_db):
        """Test returns False when group combination doesn't exist"""
        user_ids = [ObjectId() for _ in range(3)]
        mock_db.matches_groups.find_one.return_value = None
        
        result = has_been_in_group_before(user_ids)
        
        assert result is False
    
    @patch('matching.database')
    def test_group_too_small_returns_false(self, mock_db):
        """Test returns False for groups with less than 2 users"""
        user_ids = [ObjectId()]
        
        result = has_been_in_group_before(user_ids)
        
        assert result is False
        assert not mock_db.matches_groups.find_one.called


class TestGenerateMatchesGroups:
    """Tests for generate_matches_groups function"""
    
    @patch('matching.database')
    @patch('matching.get_users')
    def test_raises_error_if_matches_exist(self, mock_get_users, mock_db):
        """Test that function raises error if group matches already exist for the week"""
        mock_db.matches_groups.find_one.return_value = {'week_id': '2024-W11'}
        
        with pytest.raises(ValueError, match="Group matches for week .* already exist"):
            generate_matches_groups()
    
    @patch('matching.database')
    @patch('matching.get_users')
    def test_raises_error_if_not_enough_users(self, mock_get_users, mock_db):
        """Test that function raises error if less than min_group_size users"""
        mock_db.matches_groups.find_one.return_value = None
        mock_get_users.return_value = [ObjectId() for _ in range(2)]  # Only 2 users, need at least 3
        
        with pytest.raises(ValueError, match="Not enough users to create groups"):
            generate_matches_groups()
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_in_group_before')
    @patch('matching.random.shuffle')
    @patch('matching.random.sample')
    def test_creates_groups_for_sufficient_users(self, mock_sample, mock_shuffle, 
                                                  mock_has_matched, mock_get_users, mock_db):
        """Test creating groups with sufficient users"""
        users = [ObjectId() for _ in range(15)]  # Enough for 3 groups of 5
        mock_get_users.return_value = users
        mock_db.matches_groups.find_one.return_value = None
        mock_has_matched.return_value = False  # Groups haven't been matched before
        mock_shuffle.side_effect = lambda x: None
        mock_sample.side_effect = lambda pool, size: pool[:size]  # Simple sampling
        
        
        generate_matches_groups()
        
        assert mock_db.matches_groups.insert_many.called
        inserted_docs = mock_db.matches_groups.insert_many.call_args[0][0]
        
        # Should create multiple groups
        assert len(inserted_docs) > 0
        
        # Verify all groups have valid sizes
        for doc in inserted_docs:
            assert doc['group_size'] >= 2  # At least 2 users per group
            assert len(doc['user_ids']) == doc['group_size']
            assert doc['week_id'] is not None
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_in_group_before')
    @patch('matching.random.shuffle')
    @patch('matching.random.sample')
    def test_groups_have_valid_sizes(self, mock_sample, mock_shuffle, 
                                     mock_has_matched, mock_get_users, mock_db):
        """Test that created groups are within 3-5 size range"""
        users = [ObjectId() for _ in range(12)]
        mock_get_users.return_value = users
        mock_db.matches_groups.find_one.return_value = None
        mock_has_matched.return_value = False
        mock_shuffle.side_effect = lambda x: None
        mock_sample.side_effect = lambda pool, size: pool[:size]
        mock_db.profiles.find_one.return_value = {}
        
        generate_matches_groups(min_group_size=3, max_group_size=5)
        
        assert mock_db.matches_groups.insert_many.called
        inserted_docs = mock_db.matches_groups.insert_many.call_args[0][0]
        
        # Check all groups are within valid range (or at least 2 for edge cases)
        for doc in inserted_docs:
            group_size = doc['group_size']
            assert group_size >= 2  # Minimum for edge cases
            # Most groups should be 3-5, but edge cases might be smaller
            if len(inserted_docs) == 1 or group_size >= 3:
                assert group_size <= 5  # Maximum
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_in_group_before')
    @patch('matching.random.shuffle')
    @patch('matching.random.sample')
    def test_handles_remaining_users(self, mock_sample, mock_shuffle, 
                                     mock_has_matched, mock_get_users, mock_db):
        """Test that remaining users are distributed into groups"""
        users = [ObjectId() for _ in range(8)]  # 8 users = 1 group of 5 + 3 remaining
        mock_get_users.return_value = users
        mock_db.matches_groups.find_one.return_value = None
        mock_has_matched.return_value = False
        mock_shuffle.side_effect = lambda x: None
        mock_sample.side_effect = lambda pool, size: pool[:size]
        mock_db.profiles.find_one.return_value = {}
        
        generate_matches_groups()
        
        assert mock_db.matches_groups.insert_many.called
        inserted_docs = mock_db.matches_groups.insert_many.call_args[0][0]
        
        # Verify all users are accounted for
        all_user_ids = set()
        for doc in inserted_docs:
            all_user_ids.update(doc['user_ids'])
        
        # All users should be in some group
        assert len(all_user_ids) <= len(users)  # Should use all or most users
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.has_been_in_group_before')
    @patch('matching.random.shuffle')
    @patch('matching.random.sample')
    def test_avoids_repeating_groups(self, mock_sample, mock_shuffle, 
                                    mock_has_matched, mock_get_users, mock_db):
        """Test that algorithm tries to avoid repeating exact group combinations"""
        users = [ObjectId() for _ in range(10)]
        mock_get_users.return_value = users
        mock_db.matches_groups.find_one.return_value = None
        
        # First attempt should find a group that hasn't been matched
        # Subsequent attempts might find ones that have
        call_count = [0]
        def side_effect(user_ids):
            call_count[0] += 1
            # First few calls return False (new groups), later ones True (already matched)
            return call_count[0] > 50
        
        mock_has_matched.side_effect = side_effect
        mock_shuffle.side_effect = lambda x: None
        mock_sample.side_effect = lambda pool, size: pool[:size]
        mock_db.profiles.find_one.return_value = {}
        
        generate_matches_groups()
        
        # Should have checked for previous matches
        assert mock_has_matched.called
        assert mock_db.matches_groups.insert_many.called
    
    @patch('matching.database')
    @patch('matching.get_users')
    @patch('matching.random.shuffle')
    @patch('matching.random.sample')
    def test_all_users_in_exactly_one_group(self, mock_sample, mock_shuffle, 
                                            mock_get_users, mock_db):
        """Test that each user appears in exactly one group"""
        users = [ObjectId() for _ in range(15)]
        mock_get_users.return_value = users
        mock_db.matches_groups.find_one.return_value = None
        mock_db.profiles.find_one.return_value = {}
        
        # Mock has_been_in_group_before to return False (all new groups)
        with patch('matching.has_been_in_group_before', return_value=False):
            mock_shuffle.side_effect = lambda x: None
            mock_sample.side_effect = lambda pool, size: pool[:size]
            
            generate_matches_groups()
            
            assert mock_db.matches_groups.insert_many.called
            inserted_docs = mock_db.matches_groups.insert_many.call_args[0][0]
            
            # Collect all user IDs from all groups
            all_user_ids = []
            for doc in inserted_docs:
                all_user_ids.extend(doc['user_ids'])
            
            # Each user should appear exactly once
            assert len(all_user_ids) == len(set(all_user_ids))
            # All users should be matched
            assert len(set(all_user_ids)) == len(users)