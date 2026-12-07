"""A name to a number or an address, from his WhatsApp chats and his Contacts, read on the Mac."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from gesture_control.mac_people import Person, find


def _whatsapp(home, chats):
    path = home / "Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite"
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE ZWACHATSESSION (ZPARTNERNAME TEXT, ZCONTACTJID TEXT, ZREMOVED INTEGER)")
        db.executemany("INSERT INTO ZWACHATSESSION VALUES (?, ?, 0)", chats)


def _contacts(home, people):
    path = home / "Library/Application Support/AddressBook/Sources/ABC/AddressBook-v22.abcddb"
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE ZABCDRECORD (Z_PK INTEGER, ZFIRSTNAME TEXT, ZLASTNAME TEXT, ZNICKNAME TEXT)")
        db.execute("CREATE TABLE ZABCDPHONENUMBER (ZOWNER INTEGER, ZFULLNUMBER TEXT)")
        db.execute("CREATE TABLE ZABCDEMAILADDRESS (ZOWNER INTEGER, ZADDRESS TEXT)")
        for pk, (first, last, nick, phone, email) in enumerate(people, 1):
            db.execute("INSERT INTO ZABCDRECORD VALUES (?, ?, ?, ?)", (pk, first, last, nick))
            if phone:
                db.execute("INSERT INTO ZABCDPHONENUMBER VALUES (?, ?)", (pk, phone))
            if email:
                db.execute("INSERT INTO ZABCDEMAILADDRESS VALUES (?, ?)", (pk, email))


class FindPeople(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp())

    def test_a_whatsapp_chat_gives_the_number(self):
        _whatsapp(self.home, [("Amma", "919800000001@s.whatsapp.net"), ("Family", "1203630@g.us")])
        self.assertEqual(find("amma", "whatsapp", self.home), [Person("Amma", "919800000001")])
        self.assertEqual(find("family", "whatsapp", self.home), [])  # a group is not a person

    def test_an_exact_name_wins_over_a_first_name(self):
        _whatsapp(self.home, [("Priya Sharma", "911@s.whatsapp.net"), ("Priya Rao", "912@s.whatsapp.net")])
        self.assertEqual(find("Priya Sharma", "whatsapp", self.home), [Person("Priya Sharma", "911")])
        self.assertEqual(len(find("priya", "whatsapp", self.home)), 2)

    def test_contacts_add_numbers_only_with_a_country_code(self):
        _contacts(self.home, [("Ravi", "Kumar", None, "+91 98000 00004", None),
                              ("Local", "Number", None, "98000 00005", None)])
        self.assertEqual(find("ravi", "whatsapp", self.home), [Person("Ravi Kumar", "919800000004")])
        self.assertEqual(find("local", "whatsapp", self.home), [])

    def test_the_same_number_twice_is_one_person(self):
        _whatsapp(self.home, [("Ravi Kumar", "919800000004@s.whatsapp.net")])
        _contacts(self.home, [("Ravi", "Kumar", None, "+919800000004", None)])
        self.assertEqual(len(find("ravi kumar", "whatsapp", self.home)), 1)

    def test_email_and_nickname_come_from_contacts(self):
        _contacts(self.home, [("Lakshmi", "Iyer", "Mom", None, "mom@example.com")])
        self.assertEqual(find("mom", "email", self.home), [Person("Mom", "mom@example.com")])

    def test_nothing_readable_is_none_not_nobody(self):
        self.assertIsNone(find("amma", "whatsapp", self.home))
        self.assertIsNone(find("amma", "email", self.home))

    def test_two_numbers_for_one_name_are_told_apart(self):
        people = [Person("Amma", "919800000001"), Person("Amma", "919800007425")]
        self.assertEqual(people[1].label(people), "Amma, number ending 7425")


if __name__ == "__main__":
    unittest.main()
