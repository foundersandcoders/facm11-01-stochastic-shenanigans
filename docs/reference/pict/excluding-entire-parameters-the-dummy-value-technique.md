## Excluding Entire Parameters - The "Dummy Value Technique"

Some test suites may require that under certain conditions entire parameters should be ignored. Negative testing (as described above) could be such a scenario. There, an error or a failure may stop the application under test and make any other parameter choices meaningless. By design, PICT will try to pack as many combinations into the fewest test cases possible, including those that contain values that will trigger failures.  In these cases, we will see testable pairs essentially wasted.  In some scenarios the ```~``` prefix can be used to prevent this, but for scenarios where it doesn't apply, we can use the "dummy value technique" instead.

PICT does not have any special handling for the dummy value technique.  To use it, you need to manually modify your model as described below.

Consider the following example where a ```P1: -1``` is a value that triggers an application error. 

    P1: -1, 0, 1
    P2:  A, B, C
    P3:  X, Y, Z
    
We want to test this condition independently and not associate any values of ```P2``` or ```P3``` with it. To accomplish that, we add a dummy value ```NA``` to parameters ```P2``` and ```P3```. That dummy value will indicate that the parameter should be ignored. We can then use constraints to make sure tests are generated correctly:

    P1: -1, 0, 1
    P2:  A, B, C, NA
    P3:  X, Y, Z, NA
    
    IF [P1] = -1  
      THEN [P2] =  "NA" AND [P3] =  "NA" 
      ELSE [P2] <> "NA" AND [P3] <> "NA";

This will result in a single test for ```P1: -1``` with ```NA``` set for ```P2``` and ```P3```. No other combinations values of ```P2``` and ```P3``` are used up for the test containing ```P1: -1```:

    P1      P2      P3
    0       C       Z
    1       B       Z
    1       C       Y
    0       A       X
    1       C       X
    0       B       X
    0       A       Y
    -1      NA      NA
    0       B       Y
    1       A       Z

The downside of this method is that constraints will get progressively more complex. For example, when additional failure inducing values are added to the model e.g. ```P2: Null```:

    P1: -1, 0, 1
    P2: A, B, C, Null, NA
    P3: X, Y, Z, NA
    
    IF [P1] = -1
      THEN [P2] = "NA" AND [P3] = "NA"
      ELSE [P2] <> "NA" AND 
         ( [P3] <> "NA" OR [P2] = "Null" );
      
    IF [P2] = "Null" OR [P2] = "NA" 
      THEN [P3] = "NA";

Two additional tests will be added (not all output shown):

    P1      P2      P3
    0       Null    NA
    1       Null    NA
		
A more concrete example: 

    OS: Windows, Ubuntu
    CPU: Intel, AMD
    DBMS: PostgreSQL, MySQL
    JavaVersion: 18, 19, 20
    DotNetVersion: 4.8, 4.8.1

The above model will generate these tests:
    
    OS          CPU     DBMS        JavaVersion     DotNetVersion
    Windows     AMD     PostgreSQL  18              4.8
    Windows     Intel   MySQL       20              4.8.1
    Ubuntu      Intel   PostgreSQL  19              4.8.1
    Ubuntu      AMD     MySQL       20              4.8
    Windows     AMD     MySQL       19              4.8
    Ubuntu      AMD     MySQL       18              4.8.1
    Windows     Intel   MySQL       18              4.8
    Ubuntu      Intel   PostgreSQL  20              4.8

The problem is that there is no .NET on Ubuntu, so the DotNetVersion parameter doesn't make any sense for those tests.  If we add "NA" and a constraint to the model, like this:

    OS: Windows, Ubuntu
    CPU: Intel, AMD
    DBMS: PostgreSQL, MySQL
    JavaVersion: 18, 19, 20
    DotNetVersion: 4.8, 4.8.1, NA
    
    IF [OS] = "Ubuntu"
      THEN [DotNetVersion] = "NA"
      ELSE [DotNetVersion] <> "NA";

... then the generated tests will be these:

    OS          CPU     DBMS        JavaVersion     DotNetVersion
    Windows     AMD     PostgreSQL  20              4.8
    Ubuntu      Intel   MySQL       18              NA
    Windows     Intel   PostgreSQL  18              4.8
    Windows     AMD     MySQL       18              4.8.1
    Windows     AMD     MySQL       19              4.8
    Ubuntu      AMD     PostgreSQL  19              NA
    Windows     Intel   PostgreSQL  19              4.8.1
    Windows     Intel   MySQL       20              4.8.1
    Ubuntu      AMD     PostgreSQL  20              NA
