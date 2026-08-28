# Full Code Explanation (Line-by-Line Breakdown)

This file contains the **actual code** from your project, broken down into blocks, with an explanation of exactly what that block is doing. If your professor points at any part of the code, you can look it up here.

---

## PART 1: `RandomPasswordGeneratorApp.java`
This file contains the Command-Line menu and the **Core Logic Engine** of your project.

### 1. The Main Menu & User Input
```java
public class RandomPasswordGeneratorApp {
    public static void main(String[] args) {
        // This is the starting point of the program.
        
        // This checks if the user passed any extra words when starting the program (Command Line Arguments).
        if (args.length > 0) {
            System.out.println("Command line argument provided: " + args[0]);
        }

        // We create the core generator object and a Scanner to read user input.
        PasswordGenerator generator = new PasswordGenerator();
        Scanner scanner = new Scanner(System.in);
        
        boolean running = true;

        // A do-while loop ensures the menu prints at least once before checking if the user wants to exit.
        do {
            System.out.println("\n--- MAIN MENU ---");
            // ... printing menu options ...
            String choice = scanner.nextLine().trim();

            switch (choice) {
                case "1":
                    // ... Option 1 code ...
```
**Explanation:** 
* `main()` is where execution starts.
* `Scanner` reads what the user types in the terminal.
* The `do-while` loop keeps the program running until `running = false;`.
* `switch (choice)` evaluates which menu option (1 through 6) the user typed.

### 2. Handling Option 1 (Custom Generation)
```java
                    try {
                        System.out.print("Enter desired password length (minimum 4): ");
                        // Integer.parseInt converts the String text they typed into an actual int number.
                        int len = Integer.parseInt(scanner.nextLine().trim()); 

                        if (len < 4) {
                            System.out.println("Error: The minimum password length is 4 characters.");
                            break; // Stops processing and goes back to the menu
                        }

                        // We ask Y/N for each character type. .equalsIgnoreCase("y") returns true if they typed 'y' or 'Y'.
                        System.out.print("Include Uppercase letters (Y/N): ");
                        boolean u = scanner.nextLine().trim().equalsIgnoreCase("y"); 
                        // ... same for lower, digits, special ...

                        // We call the core generation method, passing the length and the 4 booleans
                        String pwd = generator.generatePassword(len, u, l, d, s);
```
**Explanation:** 
* `Integer.parseInt` is a Wrapper class method. If the user types letters instead of a number, it will fail and jump to the `catch (NumberFormatException e)` block.
* `equalsIgnoreCase("y")` is a String method that ignores case sensitivity.

### 3. Saving to File
```java
                        System.out.print("Save password to file (passwords.txt)? (Y/N): ");
                        if (scanner.nextLine().trim().equalsIgnoreCase("y")) {
                            System.out.print("Enter Account / Purpose: ");
                            String account = scanner.nextLine().trim();
                            // Calls the method to save it to disk
                            boolean saved = generator.savePasswordToFile(account, pwd, "passwords.txt");
                        }
```
**Explanation:** If they say yes, it passes the tag (like "Google") and the password to the `savePasswordToFile` method.

### 4. Custom Exception Class
```java
class InvalidPasswordCriteriaException extends Exception {
    public InvalidPasswordCriteriaException(String message) {
        super(message); // Passes the error message to the parent Exception class
    }
}
```
**Explanation:** This is a **User-Defined Checked Exception**. We created it so that if the user unchecks all boxes, or enters a bad length, we can `throw new InvalidPasswordCriteriaException("Error message")` to handle it gracefully instead of crashing. `super(message)` sends the string to the parent `Exception` class.

### 5. Abstract Classes and Interfaces
```java
interface PasswordEvaluator {
    String evaluateStrength(String password);
    int calculateEntropyScore(String password);
}

abstract class AbstractPasswordService {
    // 'final' means these constants can never be changed. 'static' means they belong to the class.
    public static final String UPPERCASE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    public static final String LOWERCASE = "abcdefghijklmnopqrstuvwxyz";
    public static final String DIGITS = "0123456789";
    public static final String SPECIAL_CHARACTERS = "!@#$%^&*()-_=+[]{}|;:,.<>?";

    // Tracks total passwords generated in the whole app.
    protected static int totalGeneratedCount = 0;

    // SecureRandom is a cryptographically strong random number generator.
    protected SecureRandom random;

    public AbstractPasswordService() {
        this.random = new SecureRandom(); // Initializing it in the constructor
    }

    // Abstract method: Any child class MUST write the code for this method.
    public abstract String generatePassword(int length, boolean useUpper, boolean useLower, boolean useDigits, boolean useSpecial) throws InvalidPasswordCriteriaException;
}
```
**Explanation:** 
* The **Interface** (`PasswordEvaluator`) is just a contract. It forces any class that uses it to write logic for scoring passwords.
* The **Abstract Class** (`AbstractPasswordService`) holds the character sets. We use `SecureRandom` instead of `Math.random()` because it is cryptographically secure (hackers can't predict it).

### 6. The Core Generator Class (Inheritance)
```java
class PasswordGenerator extends AbstractPasswordService implements PasswordEvaluator {
    private int defaultLength;

    public PasswordGenerator() {
        super(); // Calls the AbstractPasswordService constructor to setup SecureRandom
        this.defaultLength = 12; // 'this' refers to this specific object's variable
    }
```
**Explanation:** `extends` means it inherits from the abstract class. `implements` means it promises to fulfill the interface. `super()` triggers the parent constructor.

### 7. The Core Password Generation Algorithm (Very Important)
```java
    @Override
    public String generatePassword(int length, boolean useUpper, boolean useLower, boolean useDigits, boolean useSpecial) throws InvalidPasswordCriteriaException {
        // 1. Validation
        if (length < 4) throw new InvalidPasswordCriteriaException("Minimum length is 4");
        if (!useUpper && !useLower && !useDigits && !useSpecial) throw new InvalidPasswordCriteriaException("Select at least one type");

        StringBuilder poolBuilder = new StringBuilder();
        List<Character> passwordChars = new ArrayList<>();

        // 2. Guarantee at least 1 character from selected types
        if (useUpper) {
            poolBuilder.append(UPPERCASE);
            // Picks exactly 1 random uppercase letter and adds it to the list
            passwordChars.add(UPPERCASE.charAt(random.nextInt(UPPERCASE.length())));
        }
        // ... (repeats for Lower, Digits, Special)

        // 3. Fill the rest of the password
        String pool = poolBuilder.toString();
        while (passwordChars.size() < length) {
            char nextChar = pool.charAt(random.nextInt(pool.length()));
            passwordChars.add(nextChar); // Add random chars from combined pool until it hits the target length
        }

        // 4. Shuffle!
        Collections.shuffle(passwordChars, random);

        // 5. Build the final string
        StringBuilder result = new StringBuilder();
        for (char c : passwordChars) {
            result.append(c);
        }

        totalGeneratedCount++; // Increment global counter
        return result.toString();
    }
```
**Explanation:** 
If a user checks Uppercase, how do we *guarantee* an uppercase letter appears? We explicitly pick one uppercase letter right away and add it to a list. Then we pick one lowercase, one digit, etc. Once the guarantees are met, we fill the rest of the length randomly. Finally, we use `Collections.shuffle()` to mix the list up, so the uppercase letter doesn't always appear at the very beginning!

### 8. File I/O (Saving to passwords.txt)
```java
    public boolean savePasswordToFile(String accountLabel, String password, String filePath) {
        File file = new File(filePath);
        // Formats the current date and time
        DateTimeFormatter dtf = DateTimeFormatter.ofPattern("dd-MMM-yyyy HH:mm:ss");
        String currentTime = LocalDateTime.now().format(dtf);

        // Try-with-resources: automatically closes the PrintWriter when done.
        // FileWriter(file, true) -> 'true' means APPEND mode (add to bottom, don't overwrite)
        try (PrintWriter writer = new PrintWriter(new FileWriter(file, true))) {
            writer.println("Account / Purpose  : " + accountLabel);
            writer.println("Generated Password : " + password);
            writer.println("Date & Time        : " + currentTime);
            return true;
        } catch (IOException e) {
            return false;
        }
    }
```
**Explanation:** This writes to disk. `FileWriter(file, true)` is critical because `true` means Append. If it was false, every time you saved a password, it would delete the old file and start fresh.

### 9. Multithreading (Batch Generation)
```java
class BatchGenerationTask implements Runnable {
    private final PasswordGenerator generator;
    private final int count;
    private final int length;

    // Constructor gets the generator, how many passwords to make, and their length
    public BatchGenerationTask(PasswordGenerator generator, int count, int length) { ... }

    @Override
    public void run() { // This code runs on a background thread
        try {
            for (int i = 1; i <= count; i++) {
                String pwd = generator.generatePassword(length, true, true, true, true);
                System.out.println("  [Thread Batch #" + i + "] " + pwd);
                Thread.sleep(80); // Pauses the thread for 80 milliseconds for visual effect
            }
        } catch (Exception e) { ... }
    }
}
```
**Explanation:** We implement `Runnable` to create a background task. The `run()` method contains the code that happens in the background. We use `Thread.sleep(80)` to slow it down slightly so the user can see them generating one by one.

---

## PART 2: `PasswordGeneratorGUI.java`
This file handles the Desktop Application window. It imports standard Java Swing UI libraries.

### 1. GUI Component Setup
```java
public class PasswordGeneratorGUI extends JFrame {
    private final PasswordGenerator generator; // The core engine
    private boolean isDarkMode = false; // State for light/dark theme

    // Variables for the buttons, checkboxes, and text boxes
    private JTextField passwordField;
    private JProgressBar strengthProgressBar;
    private JCheckBox upperBox;
    // ...
```
**Explanation:** `extends JFrame` means this class IS a graphical window. We define all the buttons and text boxes as instance variables at the top so we can access them in any method.

### 2. Action Listeners (Clicking a Button)
```java
        // Inside initUI():
        generateButton = createStyledButton("Generate Password", ...);
        // When clicked, run the generateSinglePassword() method
        generateButton.addActionListener(e -> generateSinglePassword());
```
**Explanation:** An `ActionListener` listens for mouse clicks. `e -> generateSinglePassword()` is a Lambda Expression (Java 8 feature) that tells the button what method to fire when clicked.

### 3. Copy to Clipboard
```java
    private void copyPasswordToClipboard() {
        String password = passwordField.getText();
        // Accesses the Operating System's clipboard and pastes the password string into it
        Toolkit.getDefaultToolkit().getSystemClipboard().setContents(new StringSelection(password), null);
    }
```
**Explanation:** This takes the text currently inside the `passwordField` textbox and uses Java's AWT Toolkit to push it into the Windows/Mac clipboard.

### 4. Multithreading in the GUI (The Most Advanced GUI Feature)
```java
    private void runBatchThreadOnGUI() {
        int count = (int) batchCountSpinner.getValue();
        int length = (int) lengthSpinner.getValue();

        // Spawn a background thread
        Thread thread = new Thread(() -> {
            try {
                for (int i = 1; i <= count; i++) {
                    String pwd = generator.generatePassword(length, useUpper, useLower, useDigits, useSpecial);
                    String logLine = String.format(" [Batch #%02d] %s\n", i, pwd);

                    // UPDATE THE UI SAFELY!
                    SwingUtilities.invokeLater(() -> {
                        batchTextArea.append(logLine);
                    });

                    Thread.sleep(80);
                }
            } catch (Exception e) { ... }
        });

        thread.start(); // This officially starts the background thread
    }
```
**Explanation:** If we generated 50 passwords directly on the main GUI thread, the app would freeze and say "Not Responding" until it finished. To fix this, we put the loop inside a `new Thread(...)` and call `thread.start()`. 

**Why `SwingUtilities.invokeLater`?**
Java Swing is NOT thread-safe. Only the main Event Dispatch Thread (EDT) is allowed to touch UI components like `batchTextArea`. If our background thread touches the text area directly, the app might crash. `invokeLater` politely sends a message to the main UI thread saying "Hey, when you have a free millisecond, please append this text for me."
