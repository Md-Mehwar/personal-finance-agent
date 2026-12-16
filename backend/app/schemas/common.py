from enum import StrEnum


class Category(StrEnum):
    FOOD = "Food and Dining"
    GROCERIES = "Groceries"
    TRANSPORTATION = "Transportation"
    SHOPPING = "Shopping"
    ENTERTAINMENT = "Entertainment"
    EDUCATION = "Education"
    HEALTHCARE = "Healthcare"
    BILLS = "Bills and Utilities"
    TRAVEL = "Travel"
    OTHER = "Other"


CATEGORIES = [category.value for category in Category]
