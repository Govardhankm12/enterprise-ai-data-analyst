const loginForm = document.getElementById("loginForm");
const loginMessage = document.getElementById("loginMessage");


loginForm.addEventListener("submit", async function (event) {

    event.preventDefault();

    const username = document.getElementById("username").value;
    const password = document.getElementById("password").value;

    loginMessage.textContent = "Logging in...";

    try {

        const formData = new URLSearchParams();

        formData.append("username", username);
        formData.append("password", password);

        const response = await fetch("/auth/login", {
            method: "POST",
            headers: {
                "Content-Type": "application/x-www-form-urlencoded"
            },
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            loginMessage.textContent =
                data.detail || "Login failed";
            return;
        }

        // Store JWT token
        localStorage.setItem(
            "access_token",
            data.access_token
        );

        // Store user role
        localStorage.setItem(
            "role",
            data.role
        );

        // Store username
        localStorage.setItem(
            "username",
            username
        );

        loginMessage.textContent = "Login successful!";

        // Temporary redirect
        window.location.href = "/frontend/dashboard.html";

    } catch (error) {

        loginMessage.textContent =
            "Unable to connect to server";

        console.error(error);
    }
});