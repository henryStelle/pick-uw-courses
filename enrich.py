import csv
import json
import requests
from bs4 import BeautifulSoup
import re


max_course_name_length = 0

def is_offering_winter(course_code: str):

    department = re.search(r'^[A-Za-z]+', course_code)
    if department is None:
        print(f"Error: {course_code} is not a valid course code")
        return False
    
    department = department.group(0).upper()

    html = ""

    # check cache for class list
    try:
        with open(f'./cache/{department}-classes.html', 'r') as f:
            html = f.read()
    except FileNotFoundError:
        # fetch the class list from the website
        print(f"Fetching {department} class list from UW website...")
        response = requests.get(f"https://ucalendar.uwaterloo.ca/2324/COURSE/course-{department}.html")
        if response.status_code == 200:
            html = response.text
            with open(f'./cache/{department}-classes.html', 'w') as f:
                f.write(html)
        else:
            print(f"Error: {response.status_code}")
            return False
        
    # parse the html
    soup = BeautifulSoup(html, 'html.parser')
    courses = soup.find_all('center')

    for course in courses:
        # code is the first 2 words
        words = course.text.split(" ")
        code = words[0].lower() + words[1]

        # check for the offering
        # eg: [Offered: W,S]

        offering = re.search(r'\[Offered:? (.*)\]', course.text)

        if offering is not None:
            offering = offering.group(1)
            # check if the course is offered in W
            if "W" in offering:
                # check if the course code matches
                if code == course_code.lower().replace(" ", ""):
                    return True
        else:
            return True # assume offered all terms

    print(f"Error: {course_code} not found in {department} class list")

    return False

# create class to hold the course information
class Course:
    # code parameter is the course code (e.g. CS 200)
    def __init__(self, code: str, description: str):
        # code is the course code (e.g. cs200)
        self.code = code.lower().replace(' ', '').strip()
        self.pretty_code = code.strip()
        self.description = description.strip()
        self.uw_flow_link = f"https://uwflow.com/course/{self.code}"
        self.offered_winter = is_offering_winter(self.code)

        global max_course_name_length
        if len(self.get_name()) > max_course_name_length:
            max_course_name_length = len(self.get_name())

        self.enrich_from_uw_flow()

    def get_name(self):
        name = self.pretty_code.strip() + ": " + self.description.strip()
        if len(name) > 150:
            name = name[:150] + "..."
        return name

    def parse_uw_flow(self, data):
        parsed = json.loads(data)
        courses = parsed['data']['course']
        assert len(courses) == 1, f"Expected 1 course, got {len(courses)} for {self.code}"
        course = courses[0]

        self.liked = course['rating']['liked']
        self.easy = course['rating']['easy']
        self.useful = course['rating']['useful']
        self.rating_count = course['rating']['filled_count']

        if self.description.strip() == "":
            self.description = course['name']


        self.is_offered_f25 = False
        # check if the course is offered in F25 in the sections
        for section in course['sections']:
            if section['term_id'] == 1259:
                self.is_offered_f25 = True
                break

        self.offering = []
        if self.is_offered_f25:
            self.offering.append("F25")
        if self.offered_winter:
            self.offering.append("W")





    def enrich_from_uw_flow(self):
        # check if the uw flow information is available in the cache (./cache/[course_code].json)
        # if not, fetch the information from the uw flow API and save it to the cache

        try:
            with open(f'./cache/{self.code}.json', 'r') as f:
                data = f.read()
                # parse the data
                self.parse_uw_flow(data)

        except FileNotFoundError:
            # fetch the information from the uw flow API
            # and save it to the cache

            print(f"Fetching {self.code} from UW Flow API...")
            
            response = requests.post(
                "https://uwflow.com/graphql",
                data="{\"operationName\":\"getCourse\",\"variables\":{\"code\":\"" + self.code + "\"},\"query\":\"query getCourse($code: String) {\\n  course(where: {code: {_eq: $code}}) {\\n    ...CourseInfo\\n    ...CourseSchedule\\n    ...CourseRequirements\\n    ...CourseRating\\n    ...CourseReviewDistribution\\n    __typename\\n  }\\n}\\n\\nfragment CourseInfo on course {\\n  id\\n  code\\n  name\\n  description\\n  profs_teaching {\\n    prof {\\n      id\\n      code\\n      name\\n      rating {\\n        liked\\n        comment_count\\n        __typename\\n      }\\n      __typename\\n    }\\n    __typename\\n  }\\n  __typename\\n}\\n\\nfragment CourseSchedule on course {\\n  id\\n  sections {\\n    id\\n    enrollment_capacity\\n    enrollment_total\\n    class_number\\n    section_name\\n    term_id\\n    updated_at\\n    meetings {\\n      days\\n      start_date\\n      end_date\\n      start_seconds\\n      end_seconds\\n      location\\n      prof {\\n        id\\n        code\\n        name\\n        __typename\\n      }\\n      is_closed\\n      is_cancelled\\n      is_tba\\n      __typename\\n    }\\n    exams {\\n      date\\n      day\\n      end_seconds\\n      is_tba\\n      location\\n      section_id\\n      start_seconds\\n      __typename\\n    }\\n    __typename\\n  }\\n  __typename\\n}\\n\\nfragment CourseRequirements on course {\\n  id\\n  antireqs\\n  prereqs\\n  coreqs\\n  postrequisites {\\n    postrequisite {\\n      id\\n      code\\n      name\\n      __typename\\n    }\\n    __typename\\n  }\\n  __typename\\n}\\n\\nfragment CourseRating on course {\\n  id\\n  rating {\\n    liked\\n    easy\\n    useful\\n    filled_count\\n    comment_count\\n    __typename\\n  }\\n  __typename\\n}\\n\\nfragment CourseReviewDistribution on course {\\n  id\\n  course_useful_buckets {\\n    value\\n    count\\n    __typename\\n  }\\n  course_easy_buckets {\\n    value\\n    count\\n    __typename\\n  }\\n  __typename\\n}\\n\"}"
            )

            # check if the response is valid
            if response.status_code == 200:
                # save the response to the cache
                with open(f'./cache/{self.code}.json', 'w') as f:
                    f.write(response.text)
                # load the data from the response
                data = json.loads(response.text)
                # parse the data
                self.parse_uw_flow(response.text)
            else:
                print(f"Error: {response.status_code}")

    def percentify(self, value):
        if value is None or value == "":
            return "(null)"

        note = "!!" if value < 0.3 else ("!" if value < 0.5 else ("+" if value > 0.7 else ""))
        
        return f"{value * 100:.0f}% {note}"

    def __repr__(self):
        return f"{self.get_name()}{(max_course_name_length + 5 - len(self.get_name())) * ' '}" \
            f"\tOffered: {','.join(self.offering)}" \
            f"\tLiked: {self.percentify(self.liked)}" \
            f"\tEasy: {self.percentify(self.easy)}" \
            f"\tUseful: {self.percentify(self.useful)}" \
            f"\t\t{self.uw_flow_link}"

    
class NotInterestedMatcher:
    def clean_course_code(self, course_code: str):
        # remove all spaces and convert to lowercase
        return course_code.lower().replace(' ', '')

    def __init__(self):
        self.not_interested = []

        with open('not_interested.csv', 'r') as f:
            reader = csv.reader(f)
            # skip the header
            next(reader)

            # read the file and add the courses to the list
            for row in reader:
                self.not_interested.append(self.clean_course_code(row[0]))


    def is_interested(self, course_code: str):
        return self.clean_course_code(course_code) not in self.not_interested


not_interested_matcher = NotInterestedMatcher()


# class to hold a list of courses matching a requirement
class CourseList:
    def __init__(self, name: str):
        self.name = name
        self.courses = []

    def add_course(self, course: Course):
        if not_interested_matcher.is_interested(course.code):
            if course.offered_winter or course.is_offered_f25:
                self.courses.append(course)

    def sort_by(self, key):
        # default null values to 0
        self.courses.sort(key=lambda course: getattr(course, key) if getattr(course, key) is not None else 0, reverse=True)

    def __repr__(self):
        heading = f"{self.name} ({len(self.courses)})"
        course_summary = "\n".join([str(course) for course in self.courses])
        return f"{heading}\n{course_summary}"

# list_a = CourseList("List A")
list_cs = CourseList("CS List")
list_ece = CourseList("ECE List")
list_extended = CourseList("Extended List")
# add science list
list_science = CourseList("Science List")


courses = []

# import list_a.csv
# with open('list_a.csv', 'r') as f:
#     list_a_reader = csv.reader(f)
#     # skip the header
#     next(list_a_reader)

#     # read the file and create Course objects if the course is offered in F25
    
#     for row in list_a_reader:
#         # create a Course object and add it to the list
#         course = Course(row[0], row[1])
#         list_a.add_course(course)

def parse_course_list(course_list: CourseList, file: str):
    with open(file, 'r') as f:
        lines = f.readlines()

        for line in lines:
            if line.startswith("#"):
                continue
            # ex line: CS 448 Database Systems Implementation
            words = line.split(" ")
            code = words[0] + " " + words[1]
            description = " ".join(words[2:])

            course = Course(code, description)
            course_list.add_course(course)

# parse_course_list(list_cs, './list_cs.txt')
# parse_course_list(list_ece, './list_ece.txt')
# list_ece.sort_by('easy')
# parse_course_list(list_extended, './list_extended.txt')
parse_course_list(list_science, './list_science.txt')

# PACS 315 for List A

# list_cs.sort_by('easy')
# print(list_cs)
# print("========================================")

# have to take ece in winter as nothing good is offered in F25
# print(list_ece)
# print("========================================")

# the extended list isn't very interesting and there are extra CS I like so...
# list_extended.sort_by('easy')
# print(list_extended)


# sort science list by easy
list_science.sort_by('easy')
print(list_science)


