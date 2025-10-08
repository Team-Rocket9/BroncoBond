import pytest
import sys
from unittest.mock import Mock, MagicMock, patch
from datetime import datetime
from bson import ObjectId


# Mock the database module BEFORE importing matching
sys.modules['database'] = MagicMock()

from matching import has_been_matched_before, generate_matches_pairs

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