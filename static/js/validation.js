/* Client-side form validation (Lab 2).
   Forms opt in with data-validate="signup|login|lost|found|profile".
   Django repeats every check on the server, so this is a convenience, not security. */
(function () {
  "use strict";

  var EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
  var PHONE_RE = /^\+?[0-9]{10,15}$/;
  var IMAGE_EXT = ["jpg", "jpeg", "png", "webp"];
  var MAX_IMAGE_BYTES = 5 * 1024 * 1024;

  /* Each rule returns an error message, or "" when the value is fine. */
  var rules = {
    required: function (label) {
      return function (value) { return value.trim() === "" ? label + " is required." : ""; };
    },
    email: function (value) {
      if (value.trim() === "") { return "Email is required."; }
      return EMAIL_RE.test(value.trim()) ? "" : "Enter a valid email address (e.g. name@example.com).";
    },
    phone: function (optional) {
      return function (value) {
        var v = value.trim();
        if (v === "") { return optional ? "" : "Phone number is required."; }
        return PHONE_RE.test(v) ? "" : "Phone must be 10-15 digits, with an optional leading +.";
      };
    },
    password: function (value) {
      if (value === "") { return "Password is required."; }
      if (value.length < 8) { return "Password must be at least 8 characters."; }
      if (!/[A-Za-z]/.test(value) || !/[0-9]/.test(value)) { return "Password must contain letters and numbers."; }
      return "";
    },
    description: function (value) {
      var v = value.trim();
      if (v === "") { return "Description is required."; }
      return v.length < 10 ? "Please describe the item in at least 10 characters." : "";
    },
    date: function (label) {
      return function (value) {
        if (value === "") { return label + " is required."; }
        var d = new Date(value + "T00:00:00");
        if (isNaN(d.getTime())) { return "Enter a valid date."; }
        var today = new Date(); today.setHours(0, 0, 0, 0);
        return d > today ? "The date cannot be in the future." : "";
      };
    },
    image: function (input) {
      if (!input.files || input.files.length === 0) { return ""; }
      var file = input.files[0];
      var ext = file.name.split(".").pop().toLowerCase();
      if (IMAGE_EXT.indexOf(ext) === -1) { return "Unsupported image type. Use JPG, PNG or WEBP."; }
      if (file.size > MAX_IMAGE_BYTES) { return "Image must not be larger than 5 MB."; }
      return "";
    }
  };

  /* Which field gets which rule, per form type. */
  var config = {
    signup: {
      username: rules.required("Username"),
      first_name: rules.required("Name"),
      email: rules.email,
      phone: rules.phone(false),
      password1: rules.password,
      password2: "match:password1"
    },
    login: { username: rules.required("Username"), password: rules.required("Password") },
    lost: {
      item_name: rules.required("Item name"), description: rules.description,
      location_lost: rules.required("Location"), date_lost: rules.date("Date lost"), image: "image"
    },
    found: {
      item_name: rules.required("Item name"), description: rules.description,
      location_found: rules.required("Location"), date_found: rules.date("Date found"), image: "image"
    },
    profile: {
      first_name: rules.required("Name"), email: rules.email,
      phone: rules.phone(true), profile_image: "image"
    }
  };

  function checkField(form, name, rule) {
    var input = form.querySelector('[name="' + name + '"]');
    if (!input) { return ""; }
    var message;
    if (rule === "image") {
      message = rules.image(input);
    } else if (typeof rule === "string" && rule.indexOf("match:") === 0) {
      var other = form.querySelector('[name="' + rule.slice(6) + '"]');
      message = (other && input.value !== other.value) ? "Passwords do not match." :
                (input.value === "" ? "Please confirm your password." : "");
    } else {
      message = rule(input.value);
    }
    showFieldState(input, message);
    return message;
  }

  function showFieldState(input, message) {
    var holder = input.parentNode;
    var box = holder.querySelector(".js-error");
    if (!box) {
      box = document.createElement("div");
      box.className = "invalid-feedback js-error";
      holder.appendChild(box);
    }
    input.classList.remove("is-valid", "is-invalid");
    if (message) {
      input.classList.add("is-invalid");
      box.textContent = message;
    } else {
      if (input.value !== "" || (input.files && input.files.length)) { input.classList.add("is-valid"); }
      box.textContent = "";
    }
  }

  function showSummary(form, type, text) {
    var box = form.querySelector(".js-form-alert");
    if (!box) {
      box = document.createElement("div");
      box.className = "js-form-alert alert";
      box.setAttribute("role", "alert");
      form.insertBefore(box, form.firstChild);
    }
    box.className = "js-form-alert alert alert-" + type;
    box.textContent = text;
  }

  function init(form) {
    var type = form.getAttribute("data-validate");
    var fields = config[type];
    if (!fields) { return; }
    form.setAttribute("novalidate", "novalidate");

    Object.keys(fields).forEach(function (name) {
      var input = form.querySelector('[name="' + name + '"]');
      if (!input) { return; }
      var evt = (input.type === "file" || input.tagName === "SELECT") ? "change" : "blur";
      input.addEventListener(evt, function () { checkField(form, name, fields[name]); });
    });

    form.addEventListener("submit", function (event) {
      var errors = 0;
      Object.keys(fields).forEach(function (name) {
        if (checkField(form, name, fields[name])) { errors += 1; }
      });
      if (errors > 0) {
        event.preventDefault();
        showSummary(form, "danger", "Please fix " + errors + " error" + (errors > 1 ? "s" : "") + " before submitting.");
        var firstBad = form.querySelector(".is-invalid");
        if (firstBad) { firstBad.focus(); }
      } else {
        showSummary(form, "success", "Everything looks good. Submitting...");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll("form[data-validate]"), init);
  });
})();
