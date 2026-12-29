from app.analytics.analyzer import analyze_results


results = [
    {
        "name": "Arun",
        "salary": 85000
    },
    {
        "name": "Priya",
        "salary": 92000
    },
    {
        "name": "Rahul",
        "salary": 78000
    }
]


analysis = analyze_results(results)

print("Analysis:")
print(analysis)