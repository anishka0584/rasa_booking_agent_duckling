from typing import Any, Text, Dict, List
from rasa_sdk import Tracker, FormValidationAction, Action
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.types import DomainDict
from rasa_sdk.events import SlotSet
from datetime import datetime, timedelta
import re

class ValidateHotelBookingForm(FormValidationAction):
    """Validates hotel booking form slots using Duckling data"""

    def name(self) -> Text:
        return "validate_hotel_booking_form"

    def parse_duckling_time(self, value: Any) -> Text:
        """Extracts and formats the date from Duckling's output"""
        if isinstance(value, dict):
            # Duckling returns a ISO timestamp: 2024-05-01T00:00:00.000-07:00
            time_str = value.get("value", "")
        else:
            time_str = value

        try:
            # Clean ISO string to get just the date portion
            date_obj = datetime.fromisoformat(time_str[:19])
            return date_obj.strftime("%d %b")
        except (ValueError, TypeError):
            return time_str

    def validate_city(
        self,
        value: Text,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> Dict[Text, Any]:
        if tracker.get_slot("requested_slot") != "city":
            return {"city": tracker.slots.get("city")}

        if not value or value.isdigit():
            dispatcher.utter_message(text="Please enter a valid city name.")
            return {"city": None}
        
        return {"city": value.title()}

    def validate_check_in_date(
        self,
        value: Any,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> Dict[Text, Any]:
        if tracker.get_slot("requested_slot") != "check_in_date":
            return {"check_in_date": tracker.slots.get("check_in_date")}

        # Duckling might return a range dictionary or a single string
        formatted_date = self.parse_duckling_time(value)
        
        if formatted_date:
            return {"check_in_date": formatted_date}
        
        dispatcher.utter_message(text="I couldn't understand that date. Please try again.")
        return {"check_in_date": None}

    def validate_check_out_date(
        self,
        value: Any,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> Dict[Text, Any]:
        if tracker.get_slot("requested_slot") != "check_out_date":
            return {"check_out_date": tracker.slots.get("check_out_date")}

        formatted_date = self.parse_duckling_time(value)
        
        if formatted_date:
            return {"check_out_date": formatted_date}
        
        dispatcher.utter_message(text="Please enter a valid check-out date.")
        return {"check_out_date": None}

    def validate_number_of_guests(
        self,
        value: Any,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> Dict[Text, Any]:
        if tracker.get_slot("requested_slot") != "number_of_guests":
            return {"number_of_guests": tracker.slots.get("number_of_guests")}

        # Duckling provides integers for the "number" dimension
        try:
            guests = int(value)
            if 1 <= guests <= 50:
                return {"number_of_guests": guests}
            dispatcher.utter_message(text="We can only accommodate 1 to 50 guests.")
        except (ValueError, TypeError):
            dispatcher.utter_message(text="Please provide a valid number for guests.")
            
        return {"number_of_guests": None}


class ActionStoreInitialMessage(Action):
    """Store initial message and extract entities provided at the start"""
    
    def name(self) -> Text:
        return "action_store_initial_message"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        latest_message = tracker.latest_message.get('text', '')
        entities = tracker.latest_message.get('entities', [])
        
        slots_to_set = [SlotSet("initial_message", latest_message)]
        validator = ValidateHotelBookingForm()

        # Extract 'time' entities from Duckling
        time_entities = [e for e in entities if e['entity'] == 'time']
        
        if time_entities:
            # Handle potential ranges (e.g., "from tomorrow to Friday")
            first_time = time_entities[0].get('additional_info', {})
            
            if first_time.get('type') == 'interval':
                # Duckling captured a range automatically
                check_in = validator.parse_duckling_time(first_time.get('from'))
                check_out = validator.parse_duckling_time(first_time.get('to'))
                slots_to_set.extend([
                    SlotSet("check_in_date", check_in),
                    SlotSet("check_out_date", check_out)
                ])
                dispatcher.utter_message(text=f"📅 Dates captured: {check_in} to {check_out}")
            else:
                # Single date provided
                check_in = validator.parse_duckling_time(time_entities[0].get('value'))
                slots_to_set.append(SlotSet("check_in_date", check_in))
                
                # If a second time entity exists, use it as check-out
                if len(time_entities) > 1:
                    check_out = validator.parse_duckling_time(time_entities[1].get('value'))
                    slots_to_set.append(SlotSet("check_out_date", check_out))

        return slots_to_set