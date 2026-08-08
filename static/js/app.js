document.addEventListener("DOMContentLoaded", () => {
    // Theme Switcher Logic
    const themeToggleBtn = document.getElementById("theme-toggle");
    const body = document.body;

    // Load saved theme
    const savedTheme = localStorage.getItem("theme") || "light";
    body.className = savedTheme + "-mode";
    updateThemeIcon(savedTheme);

    if (themeToggleBtn) {
        themeToggleBtn.addEventListener("click", () => {
            const currentTheme = body.classList.contains("light-mode") ? "light" : "dark";
            const newTheme = currentTheme === "light" ? "dark" : "light";
            body.className = newTheme + "-mode";
            localStorage.setItem("theme", newTheme);
            updateThemeIcon(newTheme);
        });
    }

    function updateThemeIcon(theme) {
        if (!themeToggleBtn) return;
        const icon = themeToggleBtn.querySelector("i");
        if (icon) {
            if (theme === "dark") {
                icon.className = "fa-solid fa-sun";
            } else {
                icon.className = "fa-solid fa-moon";
            }
        }
    }

    // Animated Counters Micro-interaction
    const counters = document.querySelectorAll(".animate-counter");
    counters.forEach(counter => {
        const target = +counter.getAttribute("data-target") || parseInt(counter.innerText) || 0;
        if (target === 0) return;
        let count = 0;
        const speed = Math.max(1, Math.floor(target / 40)); // speed steps

        counter.innerText = "0";
        const updateCount = () => {
            count += speed;
            if (count < target) {
                counter.innerText = count;
                setTimeout(updateCount, 25);
            } else {
                counter.innerText = target;
            }
        };
        updateCount();
    });

    // SocketIO notifications
    try {
        const socket = io();
        socket.on("notification", (data) => {
            showNotification(data.message);
            // Automatically reload the page after 1.5 seconds so changes are visible instantly
            setTimeout(() => {
                window.location.reload();
            }, 1500);
        });
    } catch (e) {
        // Silently skip if socket.io is not active or offline
    }

    function showNotification(message) {
        const container = document.querySelector(".content-container");
        if (!container) return;
        const alertDiv = document.createElement("div");
        alertDiv.className = "flash-alert alert-info";
        alertDiv.innerHTML = `
            <span>${message}</span>
            <button class="close-flash" onclick="this.parentElement.style.display='none';">&times;</button>
        `;
        container.insertBefore(alertDiv, container.firstChild);
    }
});

// Dynamic Loader for canvas-confetti for beautiful micro-interactions
function loadConfettiAndTrigger(callback) {
    if (window.confetti) {
        callback();
    } else {
        const script = document.createElement("script");
        script.src = "https://cdn.jsdelivr.net/npm/canvas-confetti@1.6.0/dist/confetti.browser.min.js";
        script.onload = () => {
            callback();
        };
        document.body.appendChild(script);
    }
}

function triggerConfetti() {
    loadConfettiAndTrigger(() => {
        // Multi-color beautiful confetti blast!
        const duration = 2.5 * 1000;
        const end = Date.now() + duration;

        (function frame() {
            window.confetti({
                particleCount: 4,
                angle: 60,
                spread: 55,
                origin: { x: 0 },
                colors: ['#1A73E8', '#34A853', '#FBBC04', '#EA4335']
            });
            window.confetti({
                particleCount: 4,
                angle: 120,
                spread: 55,
                origin: { x: 1 },
                colors: ['#1A73E8', '#34A853', '#FBBC04', '#EA4335']
            });

            if (Date.now() < end) {
                requestAnimationFrame(frame);
            }
        }());
    });
}

function triggerParticles(event) {
    // Click-based yellow / blue particle blast on points purchase click!
    loadConfettiAndTrigger(() => {
        const x = event ? (event.clientX / window.innerWidth) : 0.5;
        const y = event ? (event.clientY / window.innerHeight) : 0.5;
        window.confetti({
            particleCount: 100,
            spread: 70,
            origin: { x: x, y: y },
            colors: ['#1A73E8', '#FBBC04', '#34A853']
        });
    });
}

// NGO Modal Helpers
function openNgoModal() {
    const modal = document.getElementById("ngoModal");
    if (modal) {
        modal.style.display = "flex";
        setTimeout(() => modal.classList.add("active"), 10);
    }
}

function closeNgoModal() {
    const modal = document.getElementById("ngoModal");
    if (modal) {
        modal.classList.remove("active");
        setTimeout(() => modal.style.display = "none", 300);
    }
}

// Close modal when user clicks outside content
window.onclick = function(event) {
    const modal = document.getElementById("ngoModal");
    if (event.target == modal) {
        closeNgoModal();
    }
}
