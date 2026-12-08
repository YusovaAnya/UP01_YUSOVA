from dataclasses import dataclass
from datetime import date, time

@dataclass
class Passenger:
    passenger_id: int
    full_name: str
    birth_date: date
    passport_series: str
    passport_number: str
    email: str

@dataclass
class Flight:
    flight_id: int
    direction: str
    flight_date: date
    flight_time: time
    model: str
    base_price: float

@dataclass
class Ticket:
    ticket_id: int
    passenger: Passenger
    flight: Flight
    seat_number: str