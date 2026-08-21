from llm import generate_response


def main():
    prompt = (
        "Create three functional requirements for an employee leave management system. Return only JSON."
    )
    try:
        resp = generate_response(prompt)
        print("--- MODEL RESPONSE START ---")
        print(resp)
        print("--- MODEL RESPONSE END ---")
    except Exception as e:
        print(f"Test failed: {e}")


if __name__ == "__main__":
    main()
    
