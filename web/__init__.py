"""MedCrypt web application: a FastAPI JSON API plus a React single-page UI.

The API is a thin transport layer over ``services/`` and ``core/``; it holds
no state between requests and never writes uploaded data to disk.
"""
